#!/usr/bin/env python3
"""Install the Blood adapter in a dedicated, revision-pinned OpenJDK checkout."""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PINS = {int(fields[0]): fields[2] for line in (ROOT / "versions.lock").read_text().splitlines()
        if (fields := line.split()) and not line.startswith("#")}


def once(text, anchor, replacement):
    if text.count(anchor) != 1:
        sys.exit(f"Expected exactly one occurrence of {anchor!r}, found {text.count(anchor)}")
    return text.replace(anchor, replacement)


def method(text, signature, body):
    """The selected upstream functions end with an unindented brace."""
    if text.count(signature) != 1:
        sys.exit("Unexpected upstream method: " + signature)
    start = text.index("{", text.index(signature))
    end = text.index("\n}", start)
    return text[:start + 1] + "\n" + body.strip("\n") + text[end:]


def include(text):
    if '#include "runtime/bloody.hpp"' in text:
        return text
    # Keep precompiled.hpp first. In an inline header stay within the guard.
    line = '#include "precompiled.hpp"'
    if line in text:
        return once(text, line, line + '\n#include "runtime/bloody.hpp"')
    pos = text.index("#include ")
    return text[:pos] + '#include "runtime/bloody.hpp"\n' + text[pos:]


def sizing(version, hs, shared, serial, read, edited):
    """Keep the per-release GC locks, logging and space updates in HotSpot."""
    age = (hs / "gc_implementation/shared/ageTable.cpp" if version == 8
           else shared / "ageTable.cpp")
    text = read(age)
    start = text.index("::compute_tenuring_threshold(")
    indent = "  " if version == 8 else "    "
    # 8u reuses age and total for diagnostics. Newer VMs have a separate
    # printing method and bypass the histogram for AlwaysTenure/NeverTenure.
    first = text.index(indent + ("while (age < table_size)" if version == 8
                                 else "size_t total = 0;"), start)
    last = text.index("result = age < MaxTenuringThreshold", first)
    call = ("uint " if version == 8 else "") + (
        "result = (uint)bj_tenure((uintptr_t)sizes, table_size, desired_survivor_size, MaxTenuringThreshold);")
    if version != 8:
        call = 'assert(sizes[0] == 0, "age zero must be empty");\n' + indent + call
    edited[age] = include(text[:first] + indent + call + text[text.index(";", last) + 1:])

    young = serial / "defNewGeneration.cpp"
    text = read(young)
    start = text.index("void DefNewGeneration::compute_new_size()")
    first = text.index("size_t alignment = Generation::GenGrain;", start)
    first = text.index("\n", first)
    last = text.index("  assert(desired_new_size <= max_new_size,", first)
    if "NewRatio" not in text[first:last] or "thread_increase_size" not in text[first:last]:
        sys.exit("Unexpected young generation sizing routine")
    edited[young] = include(text[:first] + f"""

  int threads_count = Threads::number_of_non_daemon_threads();
  size_t thread_increase_size = bj_allowance(threads_count > 0 ? threads_count : 0, NewSizeThreadIncrease);
  size_t desired_new_size = bj_young(new_size_before, old_size / NewRatio,
                                     thread_increase_size, alignment,
                                     min_new_size, max_new_size, {int(version == 8)});
""" + text[last:])

    old = (shared / "generation.cpp" if version == 8 else
           shared / "cardGeneration.cpp" if version <= 16 else serial / "tenuredGeneration.cpp")
    initial = "spec()->init_size()" if version == 8 else "OldSize" if version == 25 else "initial_size()"
    text = read(old)
    for bound in ("min", "max"):
        variable = bound + "imum_desired_capacity"
        first = text.index(f"const double {bound}_tmp = used_after_gc /")
        last = text.index(f"{variable} = MAX2({variable},", first)
        end = text.index(";", last) + 1
        if initial not in text[last:end]:
            sys.exit("Unexpected initial capacity in old generation")
        text = (text[:first] + f"size_t {variable} = bj_old(used_after_gc, {bound.title()}HeapFreeRatio, "
                f"{initial}, reserved().byte_size());" + text[end:])
    edited[old] = include(text)


def recovery(version):
    old = version == 8
    current = version == 25
    gch = "gch->" if old else ""
    gen = "number_of_generations() - 1" if old else "GenCollectedHeap::OldGen"
    locker = "GC_locker" if old else "GCLocker"
    null = "nullptr" if version >= 21 else "NULL"
    if current:
        start = """  const bool locked = false;
  const bool can_grow = true;
  const bool young_safe = _young_gen->should_allocate(size, is_tlab);"""
        collect = "collect_at_safepoint(action == 2);"
        final = "do_full_collection(true);"
    else:
        start = ("  GenCollectedHeap* gch = GenCollectedHeap::heap();\n" if old else "") + f"""  GCCauseSetter cause({"gch" if old else "this"}, GCCause::_allocation_failure);
  const bool locked = {locker}::is_active_and_needs_gc();
  const bool can_grow = !locked || !{gch}is_maximal_no_gc();
  const bool young_safe = !locked && !{gch}incremental_collection_will_fail(false);"""
        collect = f"{gch}do_collection(action == 2, false, size, is_tlab, {gen});"
        final = f"{gch}do_collection(true, true, size, is_tlab, {gen});"
    return f"""
  assert(size != 0, "empty request");
{start}
  // Blood selects the next step. Safepoints, JNI locks and reference
  // processing must stay under HotSpot's own VM operation protocol.
  for (uint step = 0; ; ++step) {{
    HeapWord* result = {null};
    const uint64_t action = bj_recover(step, young_safe, locked, can_grow, {int(current)});
    switch (action) {{
      case 0: return {null};
      case 1:
      case 2:
        {collect}
        break;
      case 3:
        result = {gch}attempt_allocation(size, is_tlab, false);
        break;
      case 4:
        result = expand_heap_and_allocate(size, is_tlab);
        break;
      case 5: {{
        UIntFlagSetting always_compact(MarkSweepAlwaysCompactCount, 1);
        {final}
        break;
      }}
      default: ShouldNotReachHere();
    }}
    if (result != {null}) {{
      assert({gch}is_in_reserved(result), "result not in heap");
      return result;
    }}
  }}
"""


def integrate(version, tree, core, check):
    def git(*args):
        return subprocess.check_output(["git", "-C", tree, *args])
    if git("rev-parse", "HEAD").decode().strip() != PINS[version]:
        sys.exit("Refusing to edit a different OpenJDK revision")
    hs = Path("hotspot/src/share/vm" if version == 8 else "src/hotspot/share")
    shared = hs / ("memory" if version == 8 else "gc/shared")
    serial = shared if version == 8 else hs / "gc/serial"
    mark = (hs / "gc_implementation/shared/markSweep.cpp" if version == 8 else
            serial / ("serialFullGC.cpp" if version == 25 else "markSweep.cpp"))
    gen = serial / "serialHeap.cpp" if version == 25 else shared / "genCollectedHeap.cpp"
    originals, edited = {}, {}

    def read(rel):
        if rel not in originals:
            originals[rel] = git("show", "HEAD:" + str(rel)).decode()
        return edited.get(rel, originals[rel])

    if version == 16:
        # Recent glibc declares uabs(int). Keep 16u's private overload set
        # together so the compiler still uses HotSpot's signed-min handling.
        paths = git("grep", "-l", "-w", "uabs", "HEAD", "--", "src/hotspot").decode()
        for line in paths.splitlines():
            path = Path(line.removeprefix("HEAD:"))
            edited[path] = re.sub(r"\buabs\(", "hotspot_uabs(", read(path))

    args = hs / "runtime/arguments.cpp"
    guard = """
  // Every materialized object must pass through bj_reserve. Reject a
  // conflicting explicit request instead of silently running another mode.
  if (UseTLAB && !FLAG_IS_DEFAULT(UseTLAB)) {
    jio_fprintf(defaultStream::error_stream(), "Bloody Java requires -XX:-UseTLAB.\\n");
    return false;
  }
  FLAG_SET_DEFAULT(UseTLAB, false);
"""
    if version == 8:
        guard += """  if (UseParallelGC || UseParallelOldGC || UseG1GC || UseConcMarkSweepGC ||
      UseParNewGC || (!UseSerialGC && !FLAG_IS_DEFAULT(UseSerialGC))) {
    jio_fprintf(defaultStream::error_stream(), "Bloody Java requires the serial collector.\\n");
    return false;
  }
  FLAG_SET_DEFAULT(UseSerialGC, true);
"""
    anchor = "bool Arguments::check_vm_args_consistency() {"
    edited[args] = once(read(args), anchor, anchor + guard)
    if version <= 16:
        edited[gen] = method(read(gen), "bool GenCollectedHeap::supports_inline_contig_alloc()",
                             "  // C1, C2 and the interpreter must enter the Blood allocator.\n  return false;")

    java = hs / "runtime/java.cpp"
    end = "    _before_exit_status = BEFORE_EXIT_DONE;"
    edited[java] = include(once(read(java), end, "    bj_report();\n" + end))

    path = shared / "space.cpp"
    text = include(read(path))
    limit = "end_value" if version == 8 else "end()"
    for prefix, concurrent in [("", 0), ("par_", 1)]:
        text = method(text, f"ContiguousSpace::{prefix}allocate_impl(size_t size",
                      f"  return (HeapWord*)bj_reserve((uintptr_t)top_addr(), (uintptr_t){limit}, size, {concurrent});")
    if version <= 11:
        text = method(text, "ContiguousSpace::allocate_aligned(size_t size)", """
  // The VM inserts a parsable filler in the alignment gap, even on failure.
  HeapWord* obj = CollectedHeap::align_allocation_or_fail(top(), end(), SurvivorAlignmentInBytes);
  if (obj == NULL) return NULL;
  set_top(obj);
  return (HeapWord*)bj_reserve((uintptr_t)top_addr(), (uintptr_t)end(), size, 0);""")
    text = once(text, "  set_top(bottom());",
                "  bloody_reset(top_addr(), bottom(), end(), bottom());")
    if version < 25:
        text = once(text, "size_t compaction_max_size = pointer_delta(end(), compact_top);",
                    "uintptr_t next = bj_plan((uintptr_t)compact_top, (uintptr_t)end(), size);")
        text = once(text, "while (size > compaction_max_size)", "while (next == 0)")
        text = once(text, "compaction_max_size = pointer_delta(cp->space->end(), compact_top);",
                    "next = bj_plan((uintptr_t)compact_top, (uintptr_t)cp->space->end(), size);")
        text = once(text, "compact_top += size;", "compact_top = (HeapWord*)next;")
        header = shared / "space.hpp"
        edited[header] = include(once(read(header), "set_top(compaction_top());",
                                      "bloody_reset(top_addr(), bottom(), end(), compaction_top());"))
    edited[path] = text

    target = hs / "gc_interface/collectedHeap.inline.hpp" if version == 8 else shared / "memAllocator.cpp"
    zero = "obj + hs, size - hs" if version == 8 else "mem + hs, _word_size - hs"
    edited[target] = include(once(read(target), f"Copy::fill_to_aligned_words({zero});",
                                  f"bloody_clear({zero});"))

    sizing(version, hs, shared, serial, read, edited)
    young = serial / "defNewGeneration.cpp"
    edited[young] = include(once(read(young), "old->age() < tenuring_threshold()",
                                  "bj_survive(old->age(), tenuring_threshold(), s, to()->free()) != 0"))
    moves = [young]
    if version < 25:
        if version < 21:
            moves.append(gen)
        moves += [shared / "generation.cpp",
                  shared / ("space.inline.hpp" if version < 21 else "space.cpp")]
        if version == 8:
            moves.append(shared / "tenuredGeneration.cpp")
    else:
        moves.append(mark)
    for path in moves:
        text = read(path)
        mapped = re.sub(r"Copy::aligned_(?:disjoint|conjoint)_words\(", "bloody_move(", text)
        if mapped == text:
            sys.exit("No move in " + str(path))
        edited[path] = include(mapped)

    pressure = shared / "collectorPolicy.cpp" if version == 8 else gen
    edited[pressure] = include(method(read(pressure), "::satisfy_failed_allocation(size_t size",
                                       recovery(version)))

    cls = "SerialFullGC" if version == 25 else "MarkSweep"
    header = mark.with_suffix(".hpp")
    marker = f"class {cls} : AllStatic {{"
    edited[header] = once(read(header), marker, marker + """
 public:
  static uint64_t bloody_visit(uint64_t queue);
 private:""")
    text = include(read(mark))
    start = text.index(f"void {cls}::follow_stack() {{")
    stop = text.index("\n}", start) + 2
    body = text[start:stop]
    # Keep each release's exact oop scanning operations. Blood schedules the
    # two queues, including objects discovered while scanning an array chunk.
    tasks = re.findall(r"\b(?:while|if) \(!_(?:marking|objarray)_stack\.is_empty\(\)\) \{\n(.*?)\n    \}", body, re.S)
    if len(tasks) != 2:
        sys.exit("Unexpected mark-stack implementation")
    text = text[:start] + f"""uint64_t {cls}::bloody_visit(uint64_t queue) {{
  if (queue == 0) {{
    if (_marking_stack.is_empty()) return 0;
{tasks[0]}
  }} else {{
    if (_objarray_stack.is_empty()) return 0;
{tasks[1]}
  }}
  return 1;
}}

extern "C" uint64_t bj_host_visit(uint64_t queue) {{
  return {cls}::bloody_visit(queue);
}}

void {cls}::follow_stack() {{
  bj_drain();
}}""" + text[stop:]
    if version == 25:
        text = once(text, """      if (words <= pointer_delta(_spaces[_index]._space->end(),
                                 _spaces[_index]._compaction_top)) {""", """      uintptr_t next = bj_plan((uintptr_t)_spaces[_index]._compaction_top,
                               (uintptr_t)_spaces[_index]._space->end(), words);
      if (next != 0) {""")
        text = once(text, "_spaces[_index]._compaction_top += words;",
                    "_spaces[_index]._compaction_top = (HeapWord*)next;")
        text = once(text, "space->set_top(new_top);",
                    "bloody_reset(space->top_addr(), space->bottom(), space->end(), new_top);")
    edited[mark] = text

    wraps = " ".join("-Wl,--wrap=" + f for f in (ROOT / "native/wrap.txt").read_text().split())
    obj = "build/bloody/native/bloody.o"
    if version == 8:
        # CHECK_JNI_RETURN_0 checks for an exception *before* its expression.
        # Check the result of makePlatformString before SetObjectArrayElement
        # consumes it. Otherwise -Xcheck:jni warns once per command-line arg.
        launcher = Path("jdk/src/share/bin/java.c")
        tail = "            (*env)->DeleteLocalRef(env, ary);\n            return str;"
        edited[launcher] = once(read(launcher), tail, """            (*env)->DeleteLocalRef(env, ary);
            if ((*env)->ExceptionCheck(env)) return NULL;
            return str;""")
        make = Path("hotspot/make/linux/makefiles/vm.make")
        edited[make] = read(make) + f"""
BLOODY_OBJ := $(GAMMADIR)/../{obj}
LIBS_VM += $(BLOODY_OBJ)
LFLAGS_VM += {wraps}
$(LIBJVM): $(BLOODY_OBJ)
"""
    else:
        make = Path("make/hotspot/lib/CompileJvm.gmk")
        edited[make] = once(read(make), "JVM_LIBS += \\", f"""BLOODY_OBJ := $(TOPDIR)/{obj}
JVM_LDFLAGS += {wraps}
JVM_LIBS += $(BLOODY_OBJ)
JVM_LIBS += \\""")
        edited[make] += "\n$(BUILD_LIBJVM_TARGET): $(BLOODY_OBJ)\n"

    # Hook the common JDK link flags. The launcher and libraries such as
    # libnio can allocate and map files without crossing HotSpot's C++ API.
    component = "build/bloody/native/component.o"
    if version == 8:
        # A flags-only change doesn't cause an 8u relink. Attach the object
        # to both final link rules (including demos), never static archives.
        common = Path("make/common/NativeCompilation.gmk")
        input_text = read(common)
        for last in ("REAL_MAPFILE", "GEN_MANIFEST"):
            rule = "$$($1_TARGET) : $$($1_EXPECTED_OBJS) $$($1_RES) $$($1_" + last + ")"
            input_text = once(input_text, rule,
                              f"$1_EXTRA_LDFLAGS += $(TOPDIR)/{component} {wraps}\n"
                              f"    {rule} $(TOPDIR)/{component}")
        edited[common] = input_text
        for lib, ldflags in (("jsig", "LFLAGS_JSIG"), ("saproc", "SA_LFLAGS")):
            path = Path(f"hotspot/make/linux/makefiles/{lib}.make")
            edited[path] = read(path) + f"""
{ldflags} += $(GAMMADIR)/../{component} {wraps}
$(LIB{lib.upper()}): $(GAMMADIR)/../{component}
"""
    else:
        common = Path("make/common/JdkNativeCompilation.gmk")
        anchor = "include NativeCompilation.gmk"
        flags = f"""ifndef BLOODY_NATIVE_LINK
BLOODY_NATIVE_LINK := $(TOPDIR)/{component} {wraps}
LDFLAGS_JDKLIB += $(BLOODY_NATIVE_LINK)
LDFLAGS_JDKEXE += $(BLOODY_NATIVE_LINK)
endif

"""
        edited[common] = once(read(common), anchor, flags + anchor)

    # Updates may replace a previous generated fragment, never a user's edit.
    record = tree / "build/bloody/native/adapter.json"
    old = json.loads(record.read_text()) if record.exists() else {}
    expected = {}
    changes = {}

    def stage(rel, data, original=None):
        dest = tree / rel
        expected[str(rel)] = hashlib.sha256(data).hexdigest()
        if dest.is_symlink() or not dest.resolve().is_relative_to(tree):
            sys.exit(f"Invalid adapter destination: {dest}")
        if dest.exists():
            actual = dest.read_bytes()
            if actual == data:
                return
            if actual != original and hashlib.sha256(actual).hexdigest() != old.get(str(rel)):
                sys.exit(f"Refusing to overwrite an unrelated edit in {dest}")
        changes[dest] = data

    for rel, text in edited.items():
        stage(rel, text.encode(), originals[rel].encode())
    for rel, source in [(hs / "runtime/bloody.hpp", ROOT / "native/bloody.hpp"),
                        (hs / "runtime/bloody_abi.h", core / "bloody_abi.h"),
                        (Path(obj), core / "bloody.o"),
                        (Path(obj).with_name("component.o"), core / "component.o")]:
        stage(rel, source.read_bytes())
    if old != expected:
        changes[record] = (json.dumps(expected, indent=2, sort_keys=True) + "\n").encode()
    if check and changes:
        sys.exit(f"JDK {version} adapter drift: " + ", ".join(str(p) for p in changes))
    for dest, data in changes.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp = dest.with_name(dest.name + ".bj-tmp")
        with temp.open("xb") as stream:
            stream.write(data)
        os.replace(temp, dest)
    print(f"JDK {version} at {PINS[version][:12]}: {len(edited)} upstream files, {len(changes)} writes")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("version", type=int, choices=PINS)
    parser.add_argument("tree", type=Path)
    parser.add_argument("core", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    integrate(args.version, args.tree.resolve(), args.core.resolve(), args.check)

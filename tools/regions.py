"""Hook suballocation inside HotSpot's reserved metadata, code and scratch regions."""
from edits import include, method, once


def metadata(version, memory, read, edited):
    path = memory / ("metachunk.cpp" if version == 8 else "metaspace/metachunk.cpp")
    text = include(read(path))
    if version <= 11:
        text = method(text, "MetaWord* Metachunk::allocate(size_t word_size)", """
  size_t next = bj_metadata(used_word_size(), this->word_size(), word_size);
  if (next == max_uintx) return NULL;
  MetaWord* result = _top;
  _top = bottom() + next;
  return result;""")
    else:
        # A modern chunk can have reserved but uncommitted words. Its caller
        # has already committed what it needs and expects allocation to succeed.
        text = once(text, "  _used_words += request_word_size;", """  size_t next = bj_metadata(_used_words, committed_words(), request_word_size);
  guarantee(next != max_uintx && next <= word_size(), "Blood: invalid metadata extent");
  _used_words = next;""")
    edited[path] = text


def code_cache(version, memory, read, edited):
    path = memory / "heap.cpp"
    text = include(read(path))
    header = "sizeof(HeapBlock)" if version == 8 else "header_size()"
    null = "nullptr" if version >= 21 else "NULL"
    text = once(text, f"  size_t number_of_segments = size_to_segments(instance_size + {header});",
                f"""  size_t number_of_segments = bj_code(instance_size, {header}, _segment_size);
  if (number_of_segments == 0) return {null};""")
    text = once(text, "  if (_next_segment + number_of_segments <= _number_of_committed_segments) {",
                """  size_t next = bj_code_end(_next_segment, _number_of_committed_segments, number_of_segments);
  if (next != 0) {""")
    text = once(text, "mark_segmap_as_used(_next_segment, _next_segment + number_of_segments",
                "mark_segmap_as_used(_next_segment, next")
    text = once(text, "_next_segment += number_of_segments;", "_next_segment = next;")
    if version == 8:
        # Keep the older VM's separate reserve for critical methods.
        text = once(text, "if (l >= length && (best_block == NULL || best_length > l)) {",
                    """if (best_length != length &&
        bj_fit(length, l, best_block == NULL ? max_uintx : best_length) != 0) {""")
    else:
        text = once(text, "    if (cur_length == length) {",
                    """    uint64_t fit = bj_fit(length, cur_length, found_length);
    if (fit == 2) {""")
        text = once(text, "if ((cur_length > length) && (cur_length < found_length)) {",
                    "if (fit == 1) {")
    edited[path] = text


def arenas(version, memory, read, edited):
    header = memory / ("allocation.hpp" if version == 8 else "arena.hpp")
    source = header.with_suffix(".cpp")
    text = read(header)
    # This header is below HotSpot's debug and logging dependencies. Include
    # only the scalar ABI to avoid a cycle in the precompiled header.
    pos = text.index("#include ")
    text = text[:pos] + '#include "runtime/bloody_abi.h"\n' + text[pos:]
    call = "bj_arena((uintptr_t)_hwm, (uintptr_t)_max, x)"
    if version <= 16:
        if text.count("if (_hwm + x > _max)") != 3:
            raise RuntimeError("Unexpected legacy Arena allocation paths")
        text = text.replace("if (_hwm + x > _max)",
                            f"uintptr_t next_hwm = {call};\n    if (next_hwm == 0)")
    else:
        text = once(text, "if (pointer_delta(_max, _hwm, 1) >= x)",
                    f"uintptr_t next_hwm = {call};\n    if (next_hwm != 0)")
    text = text.replace("_hwm += x;", "_hwm = (char*)next_hwm;")
    text = once(text, "((char*)ptr) + size == _hwm",
                "bj_tail((uintptr_t)_hwm, (uintptr_t)ptr, size) != 0")
    edited[header] = text

    text = read(source)
    text = once(text, "  void* result = _hwm;\n  _hwm += x;", f"""  void* result = _hwm;
  uintptr_t next_hwm = {call};
  guarantee(next_hwm != 0, "Blood: arena growth failed to fit request");
  _hwm = (char*)next_hwm;""")
    if version <= 16:
        text = once(text, "if (_hwm + x > _max)",
                    f"uintptr_t next_hwm = {call};\n  if (next_hwm == 0)")
        text = once(text, "_hwm += x;", "_hwm = (char*)next_hwm;")
    tail = "bj_tail((uintptr_t)_hwm, (uintptr_t)c_old, old_size) != 0"
    resize = "bj_arena((uintptr_t)c_old, (uintptr_t)_max, corrected_new_size)"
    if version < 25:
        text = once(text, "if( c_old+old_size == _hwm)", f"if ({tail})")
        text = once(text, "_hwm = c_old+new_size;",
                    "_hwm = (char*)bj_arena((uintptr_t)c_old, (uintptr_t)_max, new_size);")
        start = text.index("  if( (c_old+old_size == _hwm)")
        end = text.index("    return c_old;", start)
        text = text[:start] + f"""  uintptr_t resized = ({tail}) ? {resize} : 0;
  if (resized != 0) {{
    _hwm = (char*)resized;
""" + text[end:]
    else:
        text = once(text, "if (c_old + old_size == _hwm)", f"if ({tail})")
        text = once(text, "if (pointer_delta(_max, c_old, 1) >= corrected_new_size)",
                    f"uintptr_t resized = {resize};\n    if (resized != 0)")
        text = once(text, "_hwm = c_old + corrected_new_size;", "_hwm = (char*)resized;")
    edited[source] = text


def region_allocators(version, hs, read, edited):
    memory = hs / "memory"
    metadata(version, memory, read, edited)
    code_cache(version, memory, read, edited)
    arenas(version, memory, read, edited)

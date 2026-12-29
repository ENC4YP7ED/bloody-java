"""Fail closed when an OpenJDK source anchor changes."""
import sys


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

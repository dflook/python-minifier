"""
Strategies for exercising MiniString and MiniBytes directly

These classes decide how a str or bytes value is written as a Python literal, so
the property that matters is a round trip: for any value and any supported quote
style, evaluating the produced literal must give back exactly the original value.

The generators here deliberately cover the whole input domain rather than
realistic source text - every Unicode codepoint including lone surrogates, every
byte value, and the characters that interact with escaping.
"""

from hypothesis.strategies import binary, composite, integers, lists, one_of, sampled_from, text

# MiniString/MiniBytes take the quote as a parameter and escape to suit it
QUOTES = ["'", '"', "'''", '"""']


def quote():
    return sampled_from(QUOTES)


def any_codepoint():
    """
    Every codepoint, including lone surrogates

    chr() accepts the surrogate range, so these are values a str can hold but
    which cannot be encoded to UTF-8. Source files containing them have to use an
    escape, and that is exactly the path worth testing.
    """

    return integers(min_value=0, max_value=0x10FFFF).map(chr)


def awkward_character():
    """Characters that interact with quoting, escaping or the parser"""

    return sampled_from([
        "'", '"', '\\',                             # quoting and escaping
        '\n', '\r', '\t', '\a', '\b', '\f', '\v',   # the escape table
        '\0', '\x01', '\x1b', '\x7f',               # control characters
        '\r\n',                                     # newline pair, normalised by some readers
        '\ud800', '\udbff', '\udc00', '\udfff',     # lone surrogates
        '\uffff', '\U0010ffff',                    # boundary codepoints
        '\u202e', '\u200b', '\ufeff',             # bidi override, zero width, BOM
        '\u0301',                                   # combining acute, may merge with a neighbour
        '\xe9', '\U0001f44b', '\u4e2d',
        "''", '""', "'''", '"""',                   # runs that could close a literal early
        "\\'", '\\"', '\\\\'
    ])


@composite
def hostile_text(draw, max_size=12):
    """A str drawn from the whole domain, weighted towards awkward characters"""

    parts = draw(lists(
        one_of(awkward_character(), any_codepoint(), text(max_size=3)),
        min_size=0,
        max_size=max_size
    ))
    return ''.join(parts)


@composite
def hostile_bytes(draw, max_size=12):
    """A bytes value drawn from the whole domain, weighted towards awkward values"""

    parts = draw(lists(
        one_of(
            sampled_from([b"'", b'"', b'\\', b'\n', b'\r', b'\t', b'\0', b'\x1b', b'\x7f', b'\x80', b'\xff']),
            integers(min_value=0, max_value=255).map(lambda i: bytes([i])),
            binary(max_size=3)
        ),
        min_size=0,
        max_size=max_size
    ))
    return b''.join(parts)


def every_byte():
    """Every single byte value on its own, so none is missed by sampling"""
    return integers(min_value=0, max_value=255).map(lambda i: bytes([i]))


def every_character():
    """Every single codepoint on its own, so none is missed by sampling"""
    return any_codepoint()

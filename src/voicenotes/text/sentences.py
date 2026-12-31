from __future__ import annotations

import re
from collections.abc import Sequence

CLOSERS = "\"'“”’»«›‹)]}"
OPENERS = "\"'„“”‚‘»«›‹([{¿¡"
ELLIPSES = ("…", "..")


def word_set(text: str) -> frozenset[str]:
    return frozenset(text.split())


NEVER_LAST = word_set(
    "abb abschn anm aufl bd bsp bspw bzw ca chr dipl dr entspr evtl exkl fr frl geb gem gest ggf ggfs hl hr "
    "hrsg ing inkl insb jh jr kap lat griech engl frz dt med mr mrs nr phil prof rer sog st str tel vgl vs "
    "verf zit zzgl abzgl approx dept fig inc ltd sr univ bes allg lfd urspr"
)
SOMETIMES_LAST = word_set("etc usw usf ff jhd jhdt mio mrd tsd std min sek max mind ms mt co al bzgl")
BEFORE_NUMBER = word_set("art abs s p pp kap bd vol ch max min no nos rn par teil sec eq")
STARTERS = word_set(
    "der die das den dem ein eine einen und oder aber also dann denn wir ich du er sie es ihr man wenn weil "
    "in im am an auf bei mit von zu nach für was wer wie wo warum wieso weshalb jetzt nun hier da so ja nein "
    "doch danach dabei damit deshalb deswegen dadurch außerdem trotzdem genau gut okay ok nicht kein keine "
    "dieser diese dieses diesen diesem jeder jede jedes alle ist sind hat haben kann können gibt heute "
    "the a and but or if when then so we i you he she it they this that these those there here now what why "
    "how who where because yes no not okay in on at for from with to all is are do does did can let next "
    "first finally however"
)
ROMAN = re.compile(r"(?=[IVX])X{0,3}(?:IX|IV|V?I{0,3})")
ORDINAL = re.compile(r"\d{1,2}(?:\.\d{1,2})*")
DOTTED_LETTERS = re.compile(r"[^\W\d_](?:\.[^\W\d_])*")


def bare(token: str) -> str:
    return token.strip(CLOSERS + OPENERS + ".,;:!?…")


def is_starter(token: str) -> bool:
    word = bare(token)
    return word[:1].isupper() and word.casefold() in STARTERS


def is_lowercase(token: str) -> bool:
    return bare(token)[:1].islower()


def is_sentence_end(tokens: Sequence[str], index: int) -> bool:
    token = tokens[index]
    core = token.rstrip(CLOSERS)
    if not core or core[-1] not in ".!?…":
        return False
    following = tokens[index + 1] if index + 1 < len(tokens) else None
    if core.endswith(ELLIPSES):
        return following is None
    if core[-1] in "!?":
        return core == token or following is None or not is_lowercase(following)
    return not _is_abbreviation(tokens, index, core[:-1].lstrip(OPENERS), following)


def _is_abbreviation(tokens: Sequence[str], index: int, stem: str, following: str | None) -> bool:
    if not stem:
        return True
    name = stem.casefold()
    next_word = bare(following) if following else ""
    if name in BEFORE_NUMBER and next_word[:1].isdigit():
        return True
    if name in NEVER_LAST:
        return following is not None
    if following is None:
        return False
    if name in SOMETIMES_LAST or ORDINAL.fullmatch(stem) or ROMAN.fullmatch(stem):
        return not is_starter(following)
    if DOTTED_LETTERS.fullmatch(stem):
        previous = tokens[index - 1].lstrip(OPENERS) if index else ""
        chained = "." in stem or (previous.endswith(".") and len(previous) == 2 and previous[0].isalpha())
        return chained or not is_starter(following)
    return False

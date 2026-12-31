from __future__ import annotations

import re
from collections import Counter

COMMON_WORDS = {
    "de": (
        "der die das den dem des ein eine einen einem einer und oder aber auch ist sind war nicht ich "
        "wir sie es er man mit für von zu zum zur im am in an auf aus bei nach wie was wenn dass als so "
        "noch haben hat wird kann dann hier ja um über"
    ),
    "en": (
        "the and is are was were not i we you it he she they a an of to in on at that this for with have "
        "has be can will what but there from by as or if so do my your his their which about been"
    ),
    "fr": (
        "le la les l d un une des du de et est pas je nous vous il elle on que qui dans pour avec sur ce "
        "mais sont au aux en par plus ne se n qu c j cette son sa ses été ou où comme tout être a à"
    ),
    "es": (
        "el la los las y es no yo que de del en un una por con para se lo le como pero más está son al "
        "su sus muy ya fue ha hay este esta también cuando porque si me te nos a o ser"
    ),
    "it": (
        "il lo la gli le e è non io che di in un una uno per con si come ma sono del della dei delle "
        "degli anche questo questa più al alla da dal nel nella ha ho hanno ci se o i a l"
    ),
    "pt": (
        "o a os as e é não eu que de em um uma por com para se como mas são do da dos das isso mais no "
        "na nos nas ao à foi ser está tem ele ela você seu sua muito também ou já"
    ),
    "nl": (
        "de het een en is zijn was niet ik wij we je ze hij van te dat die dit in op met voor maar ook "
        "als er naar aan om bij door uit over worden wordt werd heeft hebben kan nog dan wel geen of"
    ),
    "pl": (
        "i w na z ze do od o po za nie to jest są się że jak ale co czy tak dla przez tego tej tym ten "
        "ta już był była było być ma mam jego jej oraz lub może ich które który która a u"
    ),
}
KNOWN = {language: frozenset(words.split()) for language, words in COMMON_WORDS.items()}
ENOUGH_HITS = 2
CLEAR_LEAD = 1.2


def detect_language(text: str) -> str | None:
    counts = Counter(re.findall(r"[^\W\d_]+", text.lower()))
    hits = {language: sum(counts[word] for word in words) for language, words in KNOWN.items()}
    (language, best), (_, second) = Counter(hits).most_common(2)
    return language if best >= ENOUGH_HITS and best >= second * CLEAR_LEAD else None

"""A professor writes that they will be away (by email, WhatsApp, SMS or a message in the application): the application
reads it, notes the request for the admin to decide, and already looks for who could replace them.

Read by word rules in French, English, Tunisian and Arabic, never by a model (like services/mode_change.py):

1. Is it their own absence? A sentence in the first person ("je serai absent", "je ne pourrai pas venir", "I can't make
   it", "ma najjamch nji", "لن أستطيع الحضور"), or an absence word ("absence", "empêchement", "malade") next to a day,
   in a message that does not speak of someone else (a candidate, "il", "elle"…), does not ask how to declare one and
   does not say "not absent". Being late is not an absence.
2. Which days? today, tomorrow, after tomorrow, a weekday (the next one; today's when they still teach today), a date
   (25/11, le 25 novembre, the 25th), a period (du 25 au 28, from Monday to Wednesday, jusqu'au 28, cette semaine, la
   semaine prochaine, pendant 3 jours), "la prochaine séance", "dans 2 jours". Hours only when both are said
   (de 18h à 20h); otherwise the whole day.
3. Then, in their conversation with the centre:
   - days understood: a request (services/absences.request, came_by = the way it came) that always waits for the admin,
     whatever Settings › Classes says, because the days were read in free words. The admin sees the words, the days
     read (and corrects them), each session in the period and who is free to replace them; accepted, each session asks
     its replacement (services/replacements.py), as for a request made from the professor's space;
   - no day said: they are asked which day, and their next message (within two days) is read for the days;
   - a refusal waiting for their answer: "je serai là" / "je ne peux toujours pas venir" answer it, as their link does;
   - "finalement je serai là" while their request waits: it is taken back.
   They get one short answer on the same way: what was read, in their language. Days in the past, or an absence longer
   than three months, are only told to the admin.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.services.ui_words import t as _t

logger = logging.getLogger(__name__)

ASK_BACK_FOR = timedelta(days=2)       # after "which day?", their next message within this time is read for the days
REFUSAL_ANSWER_FOR = timedelta(days=21)
TAKE_BACK_FOR = timedelta(days=14)
WAYS = ("email", "whatsapp", "sms", "app")


# ----------------------------------------------------------------------
# Reading the words
# ----------------------------------------------------------------------

def _plain(text: str) -> str:
    """Lower case, accents and Arabic hamzas taken off, apostrophes as spaces, Arabic digits as 0-9."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    text = re.sub(r"[’'`´ʼ]", " ", text).replace("ى", "ي").replace("ـ", "")
    return text


def _any(patterns) -> re.Pattern:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.IGNORECASE)


# Their own absence, said in the first person.
_ME_AWAY = _any([
    # French
    r"\bje\s+(?:serai|serais|suis|vais\s+etre|risque\s+d\s+etre)\s+(?:absente?|indisponible|malade|souffrante?|en\s+conge|"
    r"en\s+deplacement|en\s+voyage|en\s+mission|empechee?|hospitalisee?|alitee?|bloquee?|retenue?)\b",
    r"\bje\s+(?:ne\s+|n\s+)?(?:serai|serais|suis|pourrai|pourrais|peux|vais|pense|crois)\s+(?:toujours\s+|vraiment\s+|malheureusement\s+|"
    r"absolument\s+|probablement\s+)?pas\s+(?:pouvoir\s+)?(?:etre\s+)?(?:la|present|presente|disponible|dispo|venir|assurer|faire|"
    r"donner|animer|enseigner|me\s+deplacer|me\s+presenter|y\s+etre|y\s+aller|rejoindre|participer)\b",
    r"\bje\s+(?:dois|devrai|devrais|vais\s+devoir|vais|voudrais|souhaite|souhaiterais|aimerais)\s+(?:m\s+absenter|"
    r"(?:annuler|reporter|decaler|deplacer)\s+(?:la|ma|les|mes|le|mon|notre|nos|cette)\s+(?:seance|seances|cours|session|sessions|classe))",
    r"\bje\s+m\s+absente(?:rai)?\b|\bm\s+absenter\b",
    r"\b(?:j\s+ai|j\s+aurai|ai)\s+(?:un|une)\s+(?:empechement|imprevu|urgence|contretemps|rendez\s*-?\s*vous\s+medical|operation)\b",
    r"\b(?:mon|ma)\s+absence\b",
    # English
    r"\bi\s*(?:will|ll|shall|am\s+going\s+to|m\s+going\s+to|might)\s+(?:be\s+)?(?:away|absent|off|out\s+of\s+town|unavailable|sick|"
    r"ill|on\s+leave|travell?ing)\b",
    r"\bi\s*(?:won\s*t|wont|will\s+not|cannot|can\s*t|cant|can\s+not|am\s+not\s+able\s+to|m\s+not\s+able\s+to|am\s+unable\s+to|"
    r"m\s+unable\s+to|won\s*t\s+be\s+able\s+to|will\s+not\s+be\s+able\s+to|couldn\s*t|could\s+not)\s+(?:come|make\s+it|teach|attend|"
    r"be\s+there|be\s+present|give|do|take|join|run|lead)\b",
    r"\bi\s*(?:am|m)\s+(?:sick|ill|unwell|away|on\s+leave|not\s+(?:feeling\s+)?well)\b",
    r"\bi\s+(?:need|have)\s+to\s+(?:cancel|postpone|move|skip|miss)\s+(?:the|my|our|tomorrow\s*s?|today\s*s?)?\s*(?:session|class|lesson|course)",
    r"\bi\s+have\s+(?:an?\s+)?(?:emergency|doctor|medical|hospital)",
    r"\bmy\s+absence\b",
    # Tunisian, in Latin letters: "I cannot come", "I don't come", "I will be absent", "I have an issue"
    r"\b(?:ma\s*)?(?:nn?ajj?amc?h|nn?ejj?emc?h|n9(?:a|e)?d(?:a|e)?rc?h|nqd(?:a|e)?rc?h)\b.{0,25}?\b(?:nji|nejji|njik|njikom|nod5ol|nodkhol|"
    r"n9arri|nqarri|n9ari|nqari|n7ather|n7adher|nhadher|nhather|na3mel|nkamel|nkoun|nemchi)\b",
    r"\b(?:ma\s+nji(?:i)?c?h|manji(?:i)?c?h|mannjic?h|ma\s+nkounc?h|mankounc?h)\b",
    r"\b(?:bech|bch|besh|bsh)\s+n(?:gh|8)ib\b|\bn(?:gh|8)ib\b",
    r"\b3andi\s+(?:dharf|dhorf|thorf|dharef|mochkla|mouchkla|urgence|rdv|rendez\s*vous|operation|3ers|3ors)\b",
    # Arabic (hamzas taken off)
    r"لن\s+(?:استطيع|اتمكن|اقدر|احضر|اتي|اكون\s+(?:حاضرا|موجودا|متاحا))",
    r"(?:ساتغيب|سوف\s+اتغيب|ساكون\s+(?:غائبا|غايب|متغيبا)|سوف\s+اكون\s+غائبا|نتغيب|باش\s+نغيب)",
    r"(?:لا|ما)\s*(?:استطيع|اقدر|نجمش|ننجمش|نقدرش)\s+(?:ان\s+)?(?:ال)?(?:حضور|مجيء|مجي|قدوم|نجي|نحضر|اجي|احضر|اتي|تدريس)",
    r"(?:مانجيش|ما\s+نجيش|منجيش|مانجمش\s+نجي|ما\s+نجمش\s+نجي)",
    r"اعتذر\s+عن\s+(?:ال)?(?:حضور|حصة|غياب|مجيء)",
    r"(?:غيابي|تغيبي)",
])
# An absence word: counts only next to a day, when nothing says it is someone else's.
_AWAY_WORD = re.compile(
    r"\b(?:absent|absente|absence|empechement|indisponible|malade|souffrant|souffrante|conge|imprevu|away|sick|unavailable|"
    r"ghayeb|ghayba|ghaieb|ghaiba|mridh|mridha|mrid)\b|مريض|غائب|غايب|متغيب|غياب|عطلة|اجازة|ظرف", re.IGNORECASE)
_SOMEONE_ELSE = re.compile(
    r"\b(?:candidats?|candidates?|etudiants?|etudiantes?|eleves?|apprenants?|stagiaires?|participants?|students?|trainees?|"
    r"il|elle|ils|elles|he|she|they|tu|toi|ton|ta|tes|lui|leur|absents|absentes|absences|presences?|appel|feuille|marquer?|"
    r"marquez|mark|marked|attendance)\b|المترشح|الطالب|الطلبة|المتكون", re.IGNORECASE)
_NOT_AWAY = re.compile(r"\b(?:pas|not|no|jamais|never|mouch|mich|mech)\s+(?:\w+\s+)?(?:absente?|malade|sick|away|ghayeb|ghayba)\b|"
                       r"(?:موش|ليس|لست|لن\s+اكون)\s+(?:\S+\s+)?(?:غائب|مريض)", re.IGNORECASE)
_HOW_TO = re.compile(r"\b(?:comment|how|kifech|kifach|kifeh)\b.{0,40}\b(?:declarer|signaler|demander|faire|declare|report|ask|"
                     r"request|na3mel|n3mel|nsajel)\b|كيف", re.IGNORECASE)
_LATE = re.compile(r"\b(?:en\s+retard|retard|late|met3a5er|mit3a5er|net3a5er|nit3a5er)\b|متاخر|ساتاخر|نتاخر", re.IGNORECASE)

# They will come after all (only acts on a request of theirs that waits, or a refusal waiting for their answer).
_AFTER_ALL = _any([
    r"\bfinalement\b.{0,40}\b(?:serai|pourrai|peux|vais\s+pouvoir|suis)\s+(?:bien\s+|quand\s+meme\s+)?(?:etre\s+)?(?:la|present|presente|"
    r"venir|assurer|disponible)\b",
    r"\bje\s+(?:serai|pourrai|peux|vais\s+pouvoir)\s+(?:finalement|quand\s+meme|enfin)\s+(?:etre\s+)?(?:la|present|presente|venir|assurer)\b",
    r"\bje\s+(?:serai|suis)\s+(?:bien\s+)?(?:la|present|presente|disponible)\s+(?:finalement|quand\s+meme|en\s+fait)\b",
    r"\b(?:annule[zr]?|oubliez|retire[zr]?|ignore[zr]?)\s+(?:ma|la|cette)\s+demande\b|\bje\s+retire\s+ma\s+demande\b",
    r"\bi\s*(?:will|ll|can|am\s+able\s+to)\s+(?:be\s+there|make\s+it|come|teach)\s+after\s+all\b|\bafter\s+all\s*,?\s*i\s*(?:will|ll|can)\b",
    r"\b(?:cancel|forget|withdraw|ignore)\s+my\s+(?:absence\s+)?request\b",
    r"\b(?:nejjem|najjem|najem|nnajem)\s+nji\b|\b(?:bech|bch)\s+nji\s+(?:normal|3adi)\b",
    r"(?:ساحضر|سوف\s+احضر|ساكون\s+حاضرا|استطيع\s+الحضور|نجم\s+نجي|الغ(?:ي|وا)\s+طلبي)",
])
# A plain "I will be there" (only read as the answer to a refusal).
_THERE = _any([
    r"\bje\s+(?:serai|suis)\s+(?:bien\s+)?(?:la|present|presente)\b",
    r"\bi\s*(?:will|ll)\s+be\s+there\b|\bi\s+(?:will|ll|can)\s+come\b",
    r"\b(?:nji|bech\s+nji|bch\s+nji)\b(?!c?h)",
    r"(?:ساحضر|ساكون\s+حاضرا|باش\s+نجي)",
])

_WEEKDAYS = {
    0: ("lundi", "monday", "ethnin", "lethnin", "el ethnin", "الاثنين", "الإثنين"),
    1: ("mardi", "tuesday", "thleth", "ethleth", "thletha", "ethletha", "الثلاثاء"),
    2: ("mercredi", "wednesday", "larb3a", "erb3a", "arb3a", "el arb3a", "الاربعاء"),
    3: ("jeudi", "thursday", "lekhmis", "lkhmis", "khmis", "el khmis", "الخميس"),
    4: ("vendredi", "friday", "الجمعة"),
    5: ("samedi", "saturday", "sebt", "essebt", "es sebt", "السبت"),
    6: ("dimanche", "sunday", "a7ad", "el a7ad", "la7ad", "الاحد"),
}
_MONTHS = {
    1: ("janvier", "janv", "january", "jan", "جانفي", "يناير"),
    2: ("fevrier", "fevr", "fev", "february", "feb", "فيفري", "فبراير"),
    3: ("mars", "march", "مارس"),
    4: ("avril", "avr", "april", "apr", "افريل", "ابريل"),
    5: ("mai", "may", "ماي", "مايو"),
    6: ("juin", "june", "jun", "جوان", "يونيو"),
    7: ("juillet", "juil", "july", "jul", "جويلية", "يوليو"),
    8: ("aout", "august", "aug", "اوت", "اغسطس"),
    9: ("septembre", "sept", "september", "sep", "سبتمبر"),
    10: ("octobre", "oct", "october", "اكتوبر"),
    11: ("novembre", "nov", "november", "نوفمبر"),
    12: ("decembre", "dec", "december", "ديسمبر"),
}
_MONTH_OF = {name: number for number, names in _MONTHS.items() for name in names}
_MONTH = "(?P<month>" + "|".join(sorted(map(re.escape, _MONTH_OF), key=len, reverse=True)) + ")"
_DAY_OF = {name: number for number, names in _WEEKDAYS.items() for name in names}
_WEEKDAY = "(?P<weekday>" + "|".join(sorted(map(re.escape, _DAY_OF), key=len, reverse=True)) + ")"
_NEXT = r"(?:\s+(?P<next>prochain|prochaine|qui\s+vient|next|el\s+jey|jey|el\s+jeya|jeya|القادم|المقبل|الجاي))?"
_ORD = r"(?:er|ere|st|nd|rd|th)?"
_NUMBER_WORDS = {"un": 1, "une": 1, "a": 1, "one": 1, "wa7ed": 1, "deux": 2, "two": 2, "zouz": 2, "trois": 3, "three": 3, "thletha": 3,
                 "quatre": 4, "four": 4, "arb3a": 4, "cinq": 5, "five": 5, "six": 6, "sept": 7, "seven": 7, "dix": 10, "ten": 10}
_COUNT = r"(?P<count>\d{1,2}|un|une|a|one|wa7ed|deux|two|zouz|trois|three|thletha|quatre|four|arb3a|cinq|five|six|sept|seven|dix|ten)"
_UNIT = r"(?P<unit>jours?|journees?|days?|ayyem|iyem|ayem|ayam|nhar|semaines?|weeks?|jem3a|jom3a|ايام|يوم|اسبوع|اسابيع)"

_PATTERNS = [
    # A range of days with its month: 25-28/11, du 25 au 28 novembre
    ("range_dm", re.compile(r"(?<![\w/])(?P<a>\d{1,2})" + _ORD + r"\s*(?:-|–|au|a|to|jusqu\s+au|until|till|ila|الى|lel)\s*(?P<b>\d{1,2})"
                            r"\s*[/.](?P<m>\d{1,2})(?:\s*[/.]\s*(?P<y>\d{2,4}))?(?![\w/])")),
    ("range_dmonth", re.compile(r"(?<![\w/])(?P<a>\d{1,2})" + _ORD + r"\s*(?:-|–|au|a|to|et|and|jusqu\s+au|ila|الى|w|و)\s*(?:le\s+|the\s+)?"
                                r"(?P<b>\d{1,2})" + _ORD + r"\s+(?:de\s+|of\s+)?" + _MONTH + r"(?:\s+(?P<y>\d{4}))?(?!\w)")),
    # du 25 au 28, entre le 25 et le 28, from the 25th to the 28th: days of this month (or the next)
    ("range_days", re.compile(r"\b(?:du|from|entre\s+le|between\s+the|men|من)\s+(?P<a>\d{1,2})" + _ORD + r"\s+(?:au|to|et\s+le|and\s+the|"
                              r"jusqu\s+au|until\s+the|lel|l|الى|حتى)\s+(?P<b>\d{1,2})" + _ORD + r"(?![\w/:h])")),
    ("dmy", re.compile(r"(?<![\w/])(?P<d>\d{1,2})\s*[/.\-]\s*(?P<m>\d{1,2})(?:\s*[/.\-]\s*(?P<y>\d{2,4}))?(?![\w/])")),
    ("dmonth", re.compile(r"(?<![\w/])(?P<d>\d{1,2})" + _ORD + r"\s+(?:de\s+|of\s+)?" + _MONTH + r"(?:\s+(?P<y>\d{4}))?(?!\w)")),
    ("monthd", re.compile(r"(?<!\w)" + _MONTH + r"\s+(?:the\s+)?(?P<d>\d{1,2})" + _ORD + r"(?!\w)")),
    ("after_tomorrow", re.compile(r"\bapres\s*-?\s*demain\b|\bday\s+after\s+tomorrow\b|\bba3d\s+(?:ghodwa|ghudwa|8odwa)\b|بعد\s+(?:غد|غدوة|بكرة)")),
    ("in_days", re.compile(r"\b(?:dans|in|ba3d|بعد)\s+(?P<count>\d{1,2}|deux|two|trois|three|zouz|thletha)\s+(?:jours?|days?|ayyem|iyem|ايام|يوم)\b")),
    ("tomorrow", re.compile(r"\b(?:demain|tomorrow|ghodwa|ghudwa|8odwa|ghodwe|bokra)\b|غدوة|غدا|بكرة")),
    ("today", re.compile(r"\b(?:aujourd\s*hui|auj|ce\s+soir|ce\s+matin|cet\s+apres\s*-?\s*midi|cet\s+aprem|today|tonight|this\s+(?:evening|"
                         r"morning|afternoon)|lyoum|el\s+youm|elyoum|lyouma|ellila|ellile)\b|اليوم|الليلة")),
    ("yesterday", re.compile(r"\b(?:hier|yesterday|lbere7|lbera7|el\s+bareh|lbareh)\b|البارح|امس")),
    ("next_week", re.compile(r"\b(?:la\s+)?semaine\s+(?:prochaine|qui\s+vient)\b|\bnext\s+week\b|\b(?:el\s+)?jem3a\s+(?:el\s+)?jey(?:a)?\b|"
                             r"الاسبوع\s+(?:القادم|المقبل|الجاي)|الجمعة\s+الجاية")),
    ("this_week", re.compile(r"\bcette\s+semaine\b|\bthis\s+week\b|\b(?:el\s+)?jem3a\s+hedhi\b|\bhedhi\s+el\s+jem3a\b|هذا\s+الاسبوع")),
    ("next_session", re.compile(r"\b(?:la\s+)?prochaine\s+(?:seance|session|classe)\b|\b(?:le\s+)?prochain\s+cours\b|\bnext\s+(?:session|class|lesson)\b|"
                                r"\b(?:el\s+)?(?:seance|sceance|cour)\s+(?:el\s+)?jey(?:a)?\b|الحصة\s+(?:القادمة|المقبلة|الجاية)")),
    ("weekday", re.compile(r"(?<!\w)" + _WEEKDAY + _NEXT + r"(?!\w)")),
    ("day_only", re.compile(r"\b(?:le|the|on\s+the|nhar|yom|au|يوم)\s+(?P<d>\d{1,2})" + _ORD + r"(?![\w/:])(?!\s*(?:h\b|heures?|hours?|min|jours?|"
                            r"days?|semaines?|weeks?|ans?|dt|dinars?|personnes?|candidats?))")),
]
_DURATION = re.compile(r"(?:\b(?:pendant|durant|for|lmodet|modet|mdet|لمدة)\s+)?(?<!\w)" + _COUNT + r"\s+" + _UNIT + r"(?!\w)")
_HOURS = re.compile(
    r"(?:\b(?:de|from|entre|between|men)\s+|من\s+)?(?<![\w:/])(?P<h1>\d{1,2})\s*(?:(?P<x1>h|:|heures?|hours?)\s*(?P<m1>\d{2})?|\s*(?P<p1>pm|am))\s*"
    r"(?P<p1b>pm|am)?\s*(?:a|to|-|–|et|and|jusqu\s+a|until|l|ila|الى|حتى|lel)\s*(?P<h2>\d{1,2})\s*(?:h|:|heures?|hours?)?\s*(?P<m2>\d{2})?"
    r"\s*(?P<p2>pm|am)?(?![\w/])")
_RANGE_BETWEEN = re.compile(r"^\s*,?\s*(?:au|a|jusqu\s+au|jusqu\s+a|to|until|till|through|-|–|->|→|ila|lin|l|lel|الى|حتى|et\s+le|and\s+the)"
                            r"\s*(?:le\s+|the\s+|el\s+)?$")
_UNTIL_BEFORE = re.compile(r"(?:\bjusqu(?:\s+au|\s+a)?|\buntil|\btill|\blin|حتى|الى\s+غاية)\s*(?:le\s+|the\s+)?$")
_IN_BEFORE = re.compile(r"(?:\bdans|\bin|\bba3d|بعد)\s*$")
_SAME_DAY = re.compile(r"^\s*,?\s*(?:le\s+|the\s+|el\s+)?$")
_REASON = re.compile(r"(?:\bcar\b|\bparce\s+qu\w*|\bbecause\b|\bsince\b|\bpour\s+(?:cause\s+d\w*|raison\s+d\w*)|\ba\s+cause\s+d\w*|\bdue\s+to\b|"
                     r"\b(?:5ater|khater|3la\s+khater|3al\s+khater)\b|لان|بسبب)\s*(?P<why>[^.!?\n؟]{3,160})", re.IGNORECASE)
_REASON_WORDS = (
    (r"\bmalade|souffrant|\bsick\b|\bill\b|\bunwell\b|mridh|mrid|مريض|grippe|fievre|fever", {"fr": "malade", "en": "sick", "ar": "مرض"}),
    (r"medecin|docteur|doctor|medical|hopital|hospital|operation|طبيب|مستشفى|tbib|sbitar", {"fr": "rendez-vous médical", "en": "a medical appointment", "ar": "موعد طبي"}),
    (r"deuil|deces|funeral|enterrement|وفاة|عزاء|mat\b|metet", {"fr": "un deuil", "en": "a bereavement", "ar": "وفاة"}),
    (r"urgence|emergency|طارئ|طوارئ", {"fr": "une urgence", "en": "an emergency", "ar": "ظرف طارئ"}),
    (r"\b(?:dharf|dhorf|thorf|dharef|mochkla|mouchkla)\b|ظرف|empechement|contretemps|imprevu",
     {"fr": "un empêchement", "en": "something that came up", "ar": "ظرف"}),
    (r"voyage|travel|deplacement|mission|سفر|safra|msefer", {"fr": "un déplacement", "en": "a trip", "ar": "سفر"}),
    (r"mariage|wedding|3ers|3ors|عرس|زفاف", {"fr": "un mariage", "en": "a wedding", "ar": "عرس"}),
    (r"examen|\bexam\b|soutenance|concours|امتحان", {"fr": "un examen", "en": "an exam", "ar": "امتحان"}),
)


def language_of(text: str) -> str:
    """The language to answer in: Arabic when the message is in Arabic letters, English when it reads English, else French
    (a message in Tunisian with Latin letters is answered in French)."""
    if re.search(r"[؀-ۿ]", text or ""):
        return "ar"
    plain = _plain(text)
    english = len(re.findall(r"\b(?:i|the|will|be|can|cannot|won|tomorrow|today|session|class|sorry|please|because|my|next|week|away)\b", plain))
    french = len(re.findall(r"\b(?:je|le|la|les|de|du|des|serai|pas|demain|seance|cours|bonjour|merci|ma|mon|semaine|absent|absente|vous)\b", plain))
    return "en" if english > french else "fr"


def is_absence(text: str) -> bool:
    """Whether the message tells their own absence (with or without a day said)."""
    return _kind(_plain(text), bool(_mentions(_plain(text)))) is not None


def _kind(plain: str, has_day: bool) -> str | None:
    """"me" (said in the first person), "word" (an absence word next to a day), or None."""
    if _ME_AWAY.search(plain):
        return "me"
    others = re.sub(r"\bil\s+y\s+a(?:ura)?\b|\bil\s+faut\b|\bs\s+il\s+(?:vous|te)\s+plait\b|\bsvp\b", " ", plain)
    if not has_day or _LATE.search(plain) or _NOT_AWAY.search(plain) or _HOW_TO.search(plain) or _SOMEONE_ELSE.search(others):
        return None
    return "word" if _AWAY_WORD.search(plain) else None


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def _hours(plain: str) -> tuple[time | None, time | None, str]:
    """(start, end, the text without them): both hours, or none."""
    for found in _HOURS.finditer(plain):
        first, second = int(found.group("h1")), int(found.group("h2"))
        m1, m2 = int(found.group("m1") or 0), int(found.group("m2") or 0)
        p1 = found.group("p1") or found.group("p1b")
        p2 = found.group("p2") or p1
        if p1 == "pm" and first < 12:
            first += 12
        if p2 == "pm" and second < 12:
            second += 12
        if not (0 <= first <= 23 and 0 <= second <= 23 and m1 < 60 and m2 < 60):
            continue
        start, end = time(first, m1), time(second, m2)
        if end <= start:
            continue
        return start, end, _blank(plain, found.start(), found.end())
    return None, None, plain


def _year_for(day: int, month: int, year: str | None, today: date) -> date | None:
    try:
        if year:
            number = int(year)
            return date(number + 2000 if number < 100 else number, month, day)
        found = date(today.year, month, day)
        if found < today - timedelta(days=7):
            found = date(today.year + 1, month, day)
        return found
    except ValueError:
        return None


def _day_of_month(day: int, today: date) -> date | None:
    """"le 25": this month when it is still to come, else the next."""
    for months_ahead in (0, 1):
        year, month = today.year + (today.month + months_ahead - 1) // 12, (today.month + months_ahead - 1) % 12 + 1
        try:
            found = date(year, month, day)
        except ValueError:
            continue
        if found >= today or months_ahead == 1:
            return found
    return None


def _mentions(plain: str, today: date | None = None, teaches_today_still: bool = False,
              next_session: date | None = None) -> list[dict]:
    """Every day (or days) said, in the order written: [{"start", "end", "first", "last"}]."""
    today = today or date.today()
    found = []
    text = plain
    for name, pattern in _PATTERNS:
        for match in list(pattern.finditer(text)):
            first = last = None
            groups = match.groupdict()
            if name == "range_dm":
                first = _year_for(int(groups["a"]), int(groups["m"]), groups["y"], today)
                last = _year_for(int(groups["b"]), int(groups["m"]), groups["y"], today)
            elif name == "range_dmonth":
                month = _MONTH_OF[groups["month"]]
                first = _year_for(int(groups["a"]), month, groups["y"], today)
                last = _year_for(int(groups["b"]), month, groups["y"], today)
            elif name == "range_days":
                first = _day_of_month(int(groups["a"]), today)
                last = None
                if first is not None:
                    try:      # the last day in the same month, or in the next one ("du 28 au 3")
                        last = (first.replace(day=int(groups["b"])) if int(groups["b"]) >= first.day
                                else (first.replace(day=28) + timedelta(days=4)).replace(day=int(groups["b"])))
                    except ValueError:
                        last = None
            elif name == "dmy":
                if not 1 <= int(groups["m"]) <= 12:
                    continue
                first = _year_for(int(groups["d"]), int(groups["m"]), groups["y"], today)
            elif name in ("dmonth", "monthd"):
                first = _year_for(int(groups["d"]), _MONTH_OF[groups["month"]], groups.get("y"), today)
            elif name == "after_tomorrow":
                first = today + timedelta(days=2)
            elif name == "in_days":
                count = groups["count"]
                first = today + timedelta(days=int(count) if count.isdigit() else _NUMBER_WORDS.get(count, 2))
            elif name == "tomorrow":
                first = today + timedelta(days=1)
            elif name == "today":
                first = today
            elif name == "yesterday":
                first = today - timedelta(days=1)
            elif name == "next_week":
                first = today + timedelta(days=7 - today.weekday())
                last = first + timedelta(days=6)
            elif name == "this_week":
                first, last = today, today + timedelta(days=6 - today.weekday())
            elif name == "next_session":
                if next_session is None:
                    continue
                first = next_session
            elif name == "weekday":
                wanted = _DAY_OF[groups["weekday"]]
                ahead = (wanted - today.weekday()) % 7
                if ahead == 0 and (groups.get("next") or not teaches_today_still):
                    ahead = 7
                first = today + timedelta(days=ahead)
            elif name == "day_only":
                first = _day_of_month(int(groups["d"]), today)
            if first is None:
                continue
            last = last if last is not None and last >= first else first
            found.append({"start": match.start(), "end": match.end(), "first": first, "last": last, "kind": name})
            text = _blank(text, match.start(), match.end())
    found.sort(key=lambda item: item["start"])
    # "samedi 29/11": the date written says the day; the weekday next to it is not another one.
    dated = ("dmy", "dmonth", "monthd", "day_only")
    kept = []
    for index, item in enumerate(found):
        neighbours = [other for other in (found[index - 1] if index else None, found[index + 1] if index + 1 < len(found) else None)
                      if other is not None and other["kind"] in dated]
        if item["kind"] == "weekday" and any(_SAME_DAY.match(plain[min(item["end"], other["end"]):max(item["start"], other["start"])])
                                             for other in neighbours):
            continue
        kept.append(item)
    return kept


def read(text: str, *, today: date | None = None, teaches_today_still: bool = False, next_session: date | None = None) -> dict:
    """What a professor's message says about an absence:
    {"absence": "me" | "word" | None, "periods": [(first, last, start, end)], "past": bool, "reason": str | None,
     "after_all": bool, "there": bool, "language": "fr" | "en" | "ar"}. Periods are the days still to come."""
    today = today or date.today()
    plain = _plain(text)
    start, end, without_hours = _hours(plain)
    mentions = _mentions(without_hours, today, teaches_today_still, next_session)
    absence = _kind(plain, bool(mentions) or bool(_DURATION.search(without_hours)))
    periods: list[list] = []
    previous = None
    for item in mentions:
        between = without_hours[previous["end"]:item["start"]] if previous is not None else ""
        if previous is not None and _RANGE_BETWEEN.match(between) and periods:
            periods[-1][1] = max(periods[-1][1], item["last"])
        elif previous is None and _UNTIL_BEFORE.search(without_hours[:item["start"]]):
            periods.append([today, item["last"]])
        else:
            periods.append([item["first"], item["last"]])
        previous = item
    duration = next((found for found in _DURATION.finditer(without_hours)
                     if not _IN_BEFORE.search(without_hours[:found.start()])), None)       # "dans 2 jours" is a day, not a length
    if duration is not None and len(periods) <= 1:
        count = duration.group("count")
        number = int(count) if count.isdigit() else _NUMBER_WORDS.get(count, 1)
        days = number * (7 if re.match(r"semaine|week|jem3a|jom3a|اسبوع|اسابيع", duration.group("unit")) else 1)
        if not periods:
            periods.append([today, today])
        if periods[0][0] == periods[0][1] and 1 <= days <= 120:
            periods[0][1] = periods[0][0] + timedelta(days=days - 1)
    kept, past = [], False
    for first, last in periods:
        if last < today:
            past = True
            continue
        kept.append((max(first, today), last, start, end))
    merged: list[tuple] = []
    for period in sorted(set(kept)):
        if merged and period[0] <= merged[-1][1] + timedelta(days=1):          # next to each other: one period
            merged[-1] = (merged[-1][0], max(merged[-1][1], period[1]), start, end)
        else:
            merged.append(period)
    return {"absence": absence, "periods": merged, "past": past and not merged, "reason": reason_of(text),
            "after_all": bool(_AFTER_ALL.search(plain)) and not _ME_AWAY.search(plain),
            "there": bool(_THERE.search(plain)) and not _ME_AWAY.search(plain), "language": language_of(text)}


def reason_of(text: str) -> str | None:
    """Why, in their words ("car j'ai un rendez-vous chez le médecin") or from a word they used (malade, examen…)."""
    found = _REASON.search(text or "")
    if found:
        return " ".join(found.group("why").split()).strip(" ,;:-")[:200] or None
    plain = _plain(text)
    language = language_of(text)
    for pattern, words in _REASON_WORDS:
        if re.search(pattern, plain):
            return words[language]
    return None


def own_words(body: str, channel: str) -> str:
    """What they wrote: an email without the earlier emails it quotes."""
    if channel != "email":
        return body or ""
    from app.services.mailbox_service import strip_quoted

    return strip_quoted(body or "")


# ----------------------------------------------------------------------
# A professor's message
# ----------------------------------------------------------------------

def _sessions_ahead(db: Session, professor, now: datetime) -> tuple[bool, date | None]:
    """(they still teach today, the day of their next session)."""
    from app.services import absences

    teaches_today, next_day = False, None
    for session, group, _ in absences.sessions_in(db, professor.id, now.date(), now.date() + timedelta(days=60)):
        ends = session.end_time or group.end_time or time(23, 59)
        if session.session_date == now.date() and datetime.combine(now.date(), ends) <= now:
            continue                     # today's, already over
        if session.session_date == now.date():
            teaches_today = True
        next_day = next_day or session.session_date
    return teaches_today, next_day


def _period_label(first: date, last: date, start, end, language: str) -> str:
    from app.models.professor_absence import ProfessorAbsence
    from app.services import absences

    probe = ProfessorAbsence(absence_date=first, end_date=last if last != first else None, start_time=start, end_time=end)
    return absences.period_label(probe, french=language == "fr")


def _sessions_text(rows: list[dict]) -> str:
    return ", ".join(f"{row['class'].name} ({row['session'].session_date:%d/%m})" for row in rows[:6]) + (" …" if len(rows) > 6 else "")


_SAY = {
    "fr": {
        "read": "Bonjour {first},\n\nBien reçu : votre absence {period} est notée{why}.\n{sessions}\nL'administration va vous répondre ; "
                "nous cherchons déjà un collègue pour vous remplacer.\n\nCe ne sont pas les bons jours ? Dites-le ici, l'administration corrigera.",
        "sessions": "Séances concernées : {list}.", "none": "Vous n'avez pas de séance dans cette période.",
        "why": ", pour {reason}",
        "read_many": "Bonjour {first},\n\nBien reçu : vos absences sont notées.\n{lines}\nL'administration va vous répondre ; nous cherchons "
                     "déjà un collègue pour vous remplacer.\n\nCe ne sont pas les bons jours ? Dites-le ici, l'administration corrigera.",
        "line": "{period} : {sessions}", "no_session": "pas de séance",
        "ask": "Bonjour {first},\n\nBien reçu. Quel jour (ou quels jours) ne pourrez-vous pas venir ? Répondez simplement, par exemple "
               "« demain », « jeudi 27/11 » ou « du 1er au 3 décembre ».",
        "already": "Bonjour {first},\n\nVotre absence {period} est déjà notée{state}.",
        "accepted": " et acceptée", "waiting": " : elle attend la réponse de l'administration",
        "long": "Bonjour {first},\n\nBien reçu. Une absence aussi longue se règle avec l'administration : elle est prévenue et revient vers vous.",
        "taken_back": "C'est noté, merci : votre demande d'absence {period} est retirée.",
        "told_admin": "Merci {first}, c'est noté : l'administration est prévenue que vous serez là {period}.",
        "there": "Merci {first}, c'est noté : vous serez là {period}.",
        "insists": "Merci {first}, votre réponse est transmise à l'administration, qui revient vers vous.",
        "subject": "Votre absence : bien reçue",
    },
    "en": {
        "read": "Hello {first},\n\nGot it: your absence {period} is noted{why}.\n{sessions}\nThe admin will answer you; we are already "
                "looking for a colleague to replace you.\n\nNot the right days? Say so here and the admin will correct them.",
        "sessions": "Sessions concerned: {list}.", "none": "You have no session in that period.",
        "why": ", because of {reason}",
        "read_many": "Hello {first},\n\nGot it: your absences are noted.\n{lines}\nThe admin will answer you; we are already looking for a "
                     "colleague to replace you.\n\nNot the right days? Say so here and the admin will correct them.",
        "line": "{period}: {sessions}", "no_session": "no session",
        "ask": "Hello {first},\n\nGot it. Which day (or days) will you be away? Just answer, for example “tomorrow”, “Thursday 27/11” "
               "or “from 1 to 3 December”.",
        "already": "Hello {first},\n\nYour absence {period} is already noted{state}.",
        "accepted": " and accepted", "waiting": ": it waits for the admin's answer",
        "long": "Hello {first},\n\nGot it. An absence that long is settled with the admin: they are told and will come back to you.",
        "taken_back": "Noted, thank you: your absence request {period} is taken back.",
        "told_admin": "Thank you {first}, noted: the admin is told you will be there {period}.",
        "there": "Thank you {first}, noted: you will be there {period}.",
        "insists": "Thank you {first}, your answer went to the admin, who will come back to you.",
        "subject": "Your absence: received",
    },
    "ar": {
        "read": "مرحبا {first}،\n\nوصلتنا رسالتك: سجّلنا غيابك {period}{why}.\n{sessions}\nستجيبك الإدارة، ونحن نبحث منذ الآن عن زميل يعوّضك."
                "\n\nليست الأيام الصحيحة؟ قلها هنا وستصححها الإدارة.",
        "sessions": "الحصص المعنية: {list}.", "none": "ليست لديك حصة في هذه الفترة.",
        "why": "، بسبب {reason}",
        "read_many": "مرحبا {first}،\n\nوصلتنا رسالتك: سجّلنا غياباتك.\n{lines}\nستجيبك الإدارة، ونحن نبحث منذ الآن عن زميل يعوّضك."
                     "\n\nليست الأيام الصحيحة؟ قلها هنا وستصححها الإدارة.",
        "line": "{period}: {sessions}", "no_session": "لا حصة",
        "ask": "مرحبا {first}،\n\nوصلتنا رسالتك. في أي يوم (أو أي أيام) لن تتمكن من الحضور؟ أجب ببساطة، مثلا «غدا» أو «الخميس 27/11» "
               "أو «من 1 إلى 3 ديسمبر».",
        "already": "مرحبا {first}،\n\nغيابك {period} مسجّل من قبل{state}.",
        "accepted": " ومقبول", "waiting": "، وهو ينتظر رد الإدارة",
        "long": "مرحبا {first}،\n\nوصلتنا رسالتك. غياب بهذا الطول يُتفق عليه مع الإدارة: أُعلمت وستعود إليك.",
        "taken_back": "شكرا، سجّلنا ذلك: سُحب طلب غيابك {period}.",
        "told_admin": "شكرا {first}، سجّلنا ذلك: أُعلمت الإدارة أنك ستكون حاضرا {period}.",
        "there": "شكرا {first}، سجّلنا أنك ستكون حاضرا {period}.",
        "insists": "شكرا {first}، أُرسل ردك إلى الإدارة وستعود إليك.",
        "subject": "غيابك: وصلنا",
    },
}


def _answer(db: Session, key: str, channel: str, text: str, language: str) -> None:
    from app.services import team_messages

    try:
        team_messages.send(db, key, text, [channel], author=team_messages.ASSISTANT, subject=_SAY[language]["subject"])
    except Exception:
        db.rollback()
        logger.exception("Absence read in a message: the answer to %s could not go.", key)


def _tell_admin(db: Session, title: str, message: str, url: str) -> None:
    from app.services.notification_service import create_notification

    create_notification(db, title=title, message=message[:500], category="ABSENCE_REQUEST", action_url=url)


def _mark(db: Session, row, state: str, absence_id: str | None = None) -> None:
    row.absence_state = state
    if absence_id:
        row.absence_id = absence_id
    db.commit()


def _asked_back(db: Session, key: str, row):
    """Their earlier message that told an absence without a day, when they were asked which day (and nothing since)."""
    from app.models.team_message import TeamMessage

    earlier = (db.query(TeamMessage).filter(TeamMessage.person == key, TeamMessage.direction == "in", TeamMessage.id != row.id,
                                             TeamMessage.created_at >= (row.created_at or datetime.utcnow()) - ASK_BACK_FOR)
               .order_by(TeamMessage.created_at.desc()).first())
    return earlier if earlier is not None and earlier.absence_state == "asked_when" else None


def on_message(db: Session, person: dict, row, text: str | None = None) -> dict | None:
    """A message a professor sent: when it tells an absence, do what the module's text says.
    Returns {"handled": True, "notified": bool, "title": str | None} or None when it is not about an absence."""
    from app.models import Professor
    from app.models.professor_absence import ProfessorAbsence
    from app.services import absences
    from app.services.schedule_utils import local_now
    from app.services.settings_service import public_base_url

    if not person or not str(person.get("key", "")).startswith("professor:") or row is None or row.direction != "in":
        return None
    professor = db.get(Professor, person["id"])
    if professor is None:
        return None
    words = own_words(text if text is not None else row.body, row.channel).strip()
    if len(words) < 4:
        return None
    now = local_now()
    teaches_today, next_day = _sessions_ahead(db, professor, now)
    said = read(words, today=now.date(), teaches_today_still=teaches_today, next_session=next_day)
    language, first_name = said["language"], absences._first_name(professor)
    say = _SAY[language]
    key, channel = person["key"], row.channel if row.channel in WAYS else "app"
    mine = db.query(ProfessorAbsence).filter(ProfessorAbsence.professor_id == professor.id).all()

    # 1. Their answer to a refusal that waits for it.
    refused = [absence for absence in mine if absences.state(absence) == "refused" and absence.token and absence.last_day >= now.date()
               and (absence.decided_at or datetime.utcnow()) >= datetime.utcnow() - REFUSAL_ANSWER_FOR]
    if refused and (said["there"] or said["after_all"] or said["absence"]):
        absence = max(refused, key=lambda item: item.decided_at or datetime.min)
        same = not said["periods"] or any(first <= absence.last_day and last >= absence.absence_date for first, last, *_ in said["periods"])
        if same:
            comes = not said["absence"]
            absences.respond(db, absence, comes, "" if comes else words[:600])
            _mark(db, row, "answered", absence.id)
            period = absences.period_label(absence, french=language == "fr")
            _answer(db, key, channel, (say["there"] if comes else say["insists"]).format(first=first_name, period=period), language)
            return {"handled": True, "notified": True, "title": None}

    # 2. They will come after all: their request that waits is taken back (an accepted one: the admin is told).
    if said["after_all"] and not said["absence"]:
        recent = [absence for absence in mine if absence.last_day >= now.date() and absences.state(absence) in ("requested", "insists", "accepted")
                  and (absence.created_at or datetime.utcnow()) >= datetime.utcnow() - TAKE_BACK_FOR]
        if said["periods"]:
            recent = [absence for absence in recent
                      if any(first <= absence.last_day and last >= absence.absence_date for first, last, *_ in said["periods"])]
        if recent:
            absence = max(recent, key=lambda item: item.created_at or datetime.min)
            period = absences.period_label(absence, french=language == "fr")
            if absences.state(absence) in absences.WAITING:
                absences.cancel(db, absence, by=professor.name)
                _mark(db, row, "taken_back", absence.id)
                _answer(db, key, channel, say["taken_back"].format(period=period), language)
                return {"handled": True, "notified": False,
                        "title": _t("{0} will come after all: their absence request is taken back", professor.name)}
            _mark(db, row, "taken_back", absence.id)
            _tell_admin(db, _t("{0} will come after all ({1}): remove their absence?", professor.name, absences.period_label(absence)),
                        words, f"/professors?tab=absences&absence={absence.id}")
            _answer(db, key, channel, say["told_admin"].format(first=first_name, period=period), language)
            return {"handled": True, "notified": True, "title": None}
        return None

    # 3. The day they were asked for, after a message that told an absence without one.
    earlier = None
    if not said["absence"] and said["periods"]:
        earlier = _asked_back(db, key, row)
        if earlier is None:
            return None
        said["absence"] = "me"
        said["reason"] = said["reason"] or reason_of(own_words(earlier.body, earlier.channel))
        words = f"{own_words(earlier.body, earlier.channel).strip()}\n{words}"
    if not said["absence"]:
        return None
    if not said["periods"]:
        if said["past"]:
            return None                  # about a day gone by: the admin reads it in the conversation
        _mark(db, row, "asked_when")
        _answer(db, key, channel, say["ask"].format(first=first_name), language)
        return {"handled": True, "notified": False,
                "title": _t("{0} will be away and did not say when: they were asked which day", professor.name)}

    base_url = public_base_url(db)
    made, already = [], []
    for first, last, start, end in said["periods"]:
        if (last - first).days + 1 > absences.LONGEST:
            _mark(db, row, "read")
            _tell_admin(db, _t("{0} writes they will be away more than three months", professor.name), words,
                        f"/inbox/team?person=professor:{professor.id}")
            _answer(db, key, channel, say["long"].format(first=first_name), language)
            return {"handled": True, "notified": True, "title": None}
        absence, done = absences.request(db, professor, first, last, start, end, said["reason"] or "", base_url,
                                         came_by=channel, words=words, message_id=(earlier or row).id)
        (already if done.get("again") else made).append((absence, done))
    first_absence = (made or already)[0][0]
    _mark(db, row, "read", first_absence.id)
    if earlier is not None:
        _mark(db, earlier, "read", first_absence.id)
    label = lambda absence: absences.period_label(absence, french=language == "fr")      # noqa: E731
    if len(made) == 1:
        absence, done = made[0]
        rows = done["check"]["sessions"]
        text_back = say["read"].format(first=first_name, period=label(absence),
                                       why=say["why"].format(reason=absence.reason) if absence.reason else "",
                                       sessions=say["sessions"].format(list=_sessions_text(rows)) if rows else say["none"])
    elif made:
        text_back = say["read_many"].format(first=first_name, lines="\n".join(
            "• " + say["line"].format(period=label(absence), sessions=_sessions_text(done["check"]["sessions"]) if done["check"]["sessions"]
                                      else say["no_session"]) for absence, done in made))
    else:
        absence = already[0][0]
        text_back = say["already"].format(first=first_name, period=label(absence),
                                          state=say["accepted"] if absences.state(absence) == "accepted" else say["waiting"])
    _answer(db, key, channel, text_back, language)
    return {"handled": True, "notified": bool(made), "title": None if made else _t("{0} wrote again about an absence already noted", professor.name)}

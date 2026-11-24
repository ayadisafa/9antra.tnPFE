"""How things work at the centre, said to whoever asks: registering, paying, being placed in a class, and how the course
runs. Only when they ask it (“comment se passe l'inscription ?”, “how do I pay?”, “kifech tetsar el 9raya?”,
“كيف يتم توزيع المجموعات؟”), never added to another answer.

What a message asks is recognised by its words, in French, English, Tunisian in Latin letters and Arabic; the answer is
made of sentences written by hand in each language and filled from the centre's own settings (the registration form,
the bank details, the reminder and pause days, the days between two programs). For a candidate, a few lines then say
where they are in it (their payment, their class, its days and hours), from their records. No language model writes it.
"""
from __future__ import annotations

import re
import unicodedata

from sqlalchemy.orm import Session

TOPICS = ("registration", "payment", "placement", "course")
LANGS = ("fr", "en", "ar", "tn")

_HOW = r"(comment|how(?! much| many| long| often)|kifech|kifeh|kifach|kifah)"
_WORKS = (r"(se passe|se passent|se deroule|se deroulent|se fait|se font|fonctionne|fonctionnent|marche|marchent|works?|"
          r"is done|are held|is held|are run|happens?|tetsar|tsir|ysir|temchi|temchiw|yet3mel|tet3mel|tkoun|ykounou)")
_COURSE = (r"(cours|formation|formations|seance|seances|classe|classes|session|sessions|lecons?|courses?|class|lessons?|"
           r"training|trainings|programme|9raya|qraya|qraia|el formation)")
# How a course runs (not “se fait”: “comment se fait l'affectation aux classes” is about the placement).
_RUNS = (r"(se passe|se passent|se deroule|se deroulent|fonctionne|fonctionnent|marche|marchent|works?|are held|is held|are run|"
         r"happens?|tetsar|tsir|ysir|temchi|temchiw|tkoun|ykounou)")
# A problem with a link, a connection or an error is not a question of how things work: the team helps.
_PROBLEM = re.compile(r"\b(lien|link|zoom|meet|teams|connect\w*|connexion|acces|access|mot de passe|password|erreur|error|bug|"
                      r"(ne|n) (marche|fonctionne)\w* (pas|plus)|doesn t work|does not work|not working|ma (ye5dem|yekhdem|temchi)ch)\b")
_PATTERNS = {
    "registration": [
        rf"\b{_HOW}\b.{{0,30}}\b{_WORKS}\b.{{0,25}}\b(inscription|inscriptions|registration|enrol\w*|sign ?up|tasjil|tsajjil)\b",
        rf"\b(inscription|registration|enrolment|enrollment|tasjil)\b.{{0,20}}\b{_WORKS}\b",
        r"\b(etapes|demarches?|procedure|processus|steps?|process|deroulement|marhal\w*)\b.{0,25}"
        r"\b(inscription|inscrire|registration|register\w*|enrol\w*|sign ?up|tasjil)\b",
        r"\b(apres|after|ba3d|baad)\b.{0,15}\b(l |mon |ma |the |my |el )?(inscription|registration|registering|tasjil)\b.{0,40}"
        r"\b(quoi|que se passe|ensuite|la suite|what|happens|next|chnowa|chnia|chneya)\b",
        r"\b(que se passe t il|qu est ce qui se passe|what happens|chnowa ysir|chnia ysir)\b.{0,15}\b(apres|after|ba3d|once)\b.{0,20}"
        r"\b(inscription|inscrit|inscrite|registration|register\w*|sign\w*|nsajel|tsajalt)\b",
    ],
    "payment": [
        rf"\b{_HOW}\b.{{0,20}}\b(payer|paye|paie|regler|pay|paying|nkhal+as|nkhal+es|tkhal+es|tkhal+as|n5al+es|nedfa3|ndfa3)\b",
        rf"\b{_HOW}\b.{{0,20}}\b{_WORKS}\b.{{0,15}}\b(le |la |les |the |el )?(paiement|paiements|reglement|payment|payments|khlas)\b",
        rf"\b(paiement|paiements|payment|payments|reglement|khlas)\b.{{0,15}}\b{_WORKS}\b",
        r"\b(moyens?|modes?|methodes?|facons?|options?|ways?|methods?|manieres?)\b.{0,6}\b(de |of |to |for )?(paiement|payer|reglement|payment|pay|paying)\b",
        r"\b(payment|paiement)\b.{0,4}\b(methods?|options?|modes?|moyens?)\b",
        r"\b(payer|pay|paye|paie|paient|payons|paiement|payment|nkhal+as|nkhal+es|tkhal+es)\b.{0,15}"
        r"\b(par mois|chaque mois|mensuel\w*|monthly|per month|each month|every month|en tranches?|par tranches?|instal+ments?|b chhar|kol chhar|fel chhar)\b",
        r"\b(ou|where|win)\b.{0,10}\b(payer|pay|nkhal+as|nkhal+es|tkhal+es)\b",
        rf"\b({_HOW[1:-1]}|ou|where|win)\b.{{0,25}}\b(envo\w*|send|donner|give|nab3ath|nab3th|nba3th)\b.{{0,15}}\b(le |the |mon |my |el )?(recu|receipt|justificatif|wasl)\b",
    ],
    "placement": [
        r"\b(comment|how|kifech|kifeh|quand|when|wa9tech|waqtech|imta)\b.{0,30}"
        r"\b(affecte\w*|affect|place|placee?s?|placed|mis|mise|mettre|integre\w*|assign\w*|put|n3adi|nod5ol|nodkhol|t7ot\w*)\b.{0,25}"
        r"\b(classe|groupe|class|group|session)\b",
        r"\b(comment|how|qui|who)\b.{0,15}\b(choisit|decide|forme|forment|constitue|formed|chosen|decided|made|organi[sz]ed)\b.{0,15}"
        r"\b(les |la |le |the )?(classes?|groupes?|groups?)\b",
        r"\b(how|comment)\b.{0,10}\b(are|sont)\b.{0,10}\b(the |les )?(classes|groups|groupes)\b.{0,6}"
        r"\b(formed|made|chosen|decided|organi[sz]ed|formes|faits|constitues|composes)\b",
        r"\b(affectation|repartition|class assignment|class placement|group assignment)\b",
        r"\b(dans quelle|which|anahi|ama)\b.{0,6}\b(classe|groupe|class|group)\b.{0,20}\b(je serai|vais je|je vais|will i|am i|serai je|bech nkoun|nkoun)\b",
    ],
    "course": [
        rf"\b{_HOW}\b.{{0,25}}\b{_RUNS}\b.{{0,25}}\b{_COURSE}\b",
        rf"\b{_COURSE}\b.{{0,20}}\b{_RUNS}\b.{{0,10}}\b(comment|how|kifech|kifeh)\b",
        rf"\b(deroulement|organisation|fonctionnement)\b.{{0,12}}\b(de la |des |du |de l )?{_COURSE}\b",
        rf"\b{_HOW}\b.{{0,10}}\b(are|is|do|does|will)\b.{{0,10}}\b(the )?{_COURSE}\b.{{0,12}}\b(held|run|given|organi[sz]ed|taught|work)\b",
    ],
}
_ARABIC = {
    "registration": [r"(كيف|كيفاش|ما هي|ماهي|شنوة|شنية).{0,20}(مراحل|خطوات|طريقة|إجراءات|اجراءات).{0,10}(التسجيل|الترسيم)",
                     r"كيف (يتم|يكون|تتم|يصير) (التسجيل|الترسيم)", r"(ماذا|شنوة|شنية) (بعد|يصير بعد) (التسجيل|الترسيم)"],
    "payment": [r"(كيف|كيفاش|وين|أين|اين).{0,10}(ندفع|أدفع|ادفع|نخلص|يتم الدفع|نخلّص|الدفع|الخلاص)",
                r"(طريقة|طرق|وسائل|كيفية) (الدفع|الخلاص)", r"(ندفع|نخلص|الدفع|الخلاص).{0,10}(كل شهر|بالشهر|شهريا|على أقساط|بالتقسيط)"],
    "placement": [r"(كيف|متى|وقتاش|كيفاش).{0,20}(توزيع|تقسيم|ندخل|أدخل|ادخل|نتحط|يتم وضعي|يتم توزيع|نتوزع).{0,20}(القسم|المجموعة|الأقسام|المجموعات|قسم|مجموعة|الفوج|الأفواج)",
                  r"(توزيع|تقسيم)\s*(المترشحين|الأقسام|المجموعات|الأفواج)"],
    "course": [r"(كيف|كيفاش|شلون).{0,15}(تجري|تسير|تكون|يتم|تصير|تمشي).{0,15}(الدروس|الحصص|الدورة|التكوين|الدراسة|القراية|الفورماسيون)",
               r"(طريقة|سير)\s*(الدروس|الحصص|التكوين|الدراسة)"],
}
# “Comment ça marche ?” and nothing else: the whole way, step by step.
_GENERIC = re.compile(r"\b(comment|how|kifech|kifeh)\b\s+(ca |cela |it |that |does it |el amr )?(marche|fonctionne|se passe|works?|tetsar|temchi)\b")
_GENERIC_ARABIC = re.compile(r"(كيف|كيفاش) (يعمل|تعمل|يمشي|تمشي) (الأمر|الامر|هذا|المركز)|كيف تسير الأمور")
_GREETING = re.compile(r"\b(bonjour|bonsoir|salut|hello|hi|aslema|ahla|salam|svp|s il vous plait|please|merci|thanks|madame|monsieur)\b")
# Leaving, money back or a complaint is not a question of how things work: a person answers it.
_NOT = re.compile(r"\b(rembours\w*|refund\w*|annul\w*|cancel\w*|plainte|complain\w*|arnaque|scam|desinscri\w*)\b")

# The assistant's concepts (knowledge_service.tokenize) each topic answers: anything else asked is for another answer.
CONCEPTS = {
    "registration": {"_register", "_payment", "_class", "_start", "_level"},
    "payment": {"_payment", "_price"},
    "placement": {"_class", "_start", "_schedule", "_level", "_register"},
    "course": {"_class", "_schedule", "_online", "_onsite", "_curriculum"},
}


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", folded).split())


def topics(text: str) -> list[str]:
    """What the message asks of how things work, in the order they are said (empty when nothing of this)."""
    from app.services import derja

    raw = text or ""
    plain = _plain(f"{raw} {derja.to_french(raw)}" if derja.is_tunisian(raw) else raw)
    if _NOT.search(plain) or _PROBLEM.search(plain) or re.search(r"استرجاع|إلغاء|الغاء|شكوى|رابط|لا يعمل|ما يخدمش", raw):
        return []
    found = [topic for topic in TOPICS
             if any(re.search(pattern, plain) for pattern in _PATTERNS[topic]) or any(re.search(pattern, raw) for pattern in _ARABIC[topic])]
    if not found:
        short = _GREETING.sub(" ", plain).split()
        if (_GENERIC.search(plain) and len(short) <= 8) or _GENERIC_ARABIC.search(raw):
            found = list(TOPICS)
    return found


def concepts(found: list[str]) -> set[str]:
    return set().union(*(CONCEPTS[topic] for topic in found)) if found else set()


def language_of(text: str) -> str:
    from app.services import howto

    return howto.language_of(text or "")


# ------------------------------------------------------------------
# The sentences, written by hand. {…} are filled from the settings.
# ------------------------------------------------------------------

_SAY = {
    "fr": {
        "registration": ("L'inscription se fait en trois étapes : 1. vous remplissez notre formulaire d'inscription : {form} ; "
                         "2. votre inscription nous arrive, vous recevez un message de bienvenue, puis un seul rappel de paiement ; "
                         "3. dès que le premier mois est réglé, vous êtes placé(e) dans une classe et un email vous dit laquelle et quand elle commence."),
        "payment": "Le prix d'une formation est un prix par mois : chaque mois se règle avant qu'il commence (le premier, pour entrer dans une classe), et vous pouvez payer plusieurs mois d'avance.",
        "ways_rib": "Vous pouvez payer par virement sur le compte du centre (RIB : {ribs}).",
        "ways_phone": "Pour le moyen de paiement, appelez-nous au {phone} : nous vous l'indiquons.",
        "ways_none": "L'équipe vous indique le moyen de paiement.",
        "receipt": "Après avoir payé, envoyez-nous une photo ou le PDF du reçu, par email ou sur WhatsApp : il est lu, puis l'équipe confirme votre paiement.",
        "remind": "{days} jours avant chaque nouveau mois, un rappel vous est envoyé.",
        "pause": "Un mois non réglé {days} jours après son début met votre accès en pause (liens des séances, fichiers et questions sur le cours) jusqu'au paiement.",
        "placement": "Dès que le premier mois est réglé, vous êtes placé(e) dans une classe de votre formation : une classe ouverte, ou une nouvelle classe créée pour vous. Un email vous dit laquelle, ses jours et ses horaires, et la date de la première séance.",
        "placement_team": "Dès que le premier mois est réglé, l'équipe vous place dans une classe de votre formation. Un email vous dit laquelle, ses jours et ses horaires, et la date de la première séance.",
        "one_at_a_time": "Une formation à la fois : si vous en suivez déjà une, la suivante commence dans une classe qui démarre environ {days} jours après la fin de la première.",
        "course": "Les séances ont lieu chaque semaine, aux jours et heures de votre classe, en ligne ou sur place. En ligne, votre lien personnel vers chaque séance vous arrive par email avant elle.",
        "course_after": "Après chaque séance, quelques questions sur ce qui a été vu vous sont envoyées : vos réponses sont corrigées et la correction vous revient.",
        "course_help": "Tant que votre classe est en cours, vos questions sur le cours vont à votre formateur, qui vous répond ; les fichiers du cours vous sont envoyés sur demande, quand l'équipe a ouvert leur partage pour votre classe.",
        "level": "Une fois le premier mois réglé, vous recevez aussi un court test de niveau, pour que votre formateur sache par où commencer.",
        "you": "Pour vous :",
        "in": "« {program} » : vous y êtes inscrit(e).",
        "owes": "« {program} » : il vous reste {left} DT à régler.",
        "paused": "« {program} » : votre accès est en pause jusqu'au paiement ({left} DT).",
        "paid": "« {program} » : vous êtes à jour de vos paiements.",
        "class_soon": "« {program} » : vous êtes dans la classe {name}, qui commence le {date}.",
        "class_now": "« {program} » : vous êtes dans la classe {name}, en cours (semaine {week}).",
        "class_done": "« {program} » : votre classe {name} est terminée.",
        "class_wait_pay": "« {program} » : vous serez placé(e) dans une classe dès le paiement du premier mois.",
        "class_wait": "« {program} » : votre paiement est reçu, votre place dans une classe est en train d'être trouvée (une formation à la fois).",
        "schedule": "Votre classe {name} : {schedule}, {mode}.",
        "online": "en ligne", "onsite": "sur place", "mixed": "en ligne et sur place",
    },
    "en": {
        "registration": ("Registering takes three steps: 1. you fill in our registration form: {form}; 2. your registration reaches us, you "
                         "get a welcome message, then one payment reminder only; 3. as soon as the first month is paid, you are placed in a class "
                         "and an email tells you which one and when it starts."),
        "payment": "A program's price is a price per month: each month is paid before it starts (the first one, to join a class), and you may pay several months ahead.",
        "ways_rib": "You can pay by bank transfer to the centre's account (RIB: {ribs}).",
        "ways_phone": "For how to pay, call us on {phone}: we will tell you.",
        "ways_none": "The team tells you how to pay.",
        "receipt": "Once you have paid, send us a photo or the PDF of the receipt, by email or on WhatsApp: it is read, then the team confirms your payment.",
        "remind": "{days} days before each new month, you get a reminder.",
        "pause": "A month not paid {days} days after it began pauses your access (session links, files and questions about the course) until it is paid.",
        "placement": "As soon as the first month is paid, you are placed in a class of your program: an open class, or a new class created for you. An email tells you which one, its days and hours, and the date of the first session.",
        "placement_team": "As soon as the first month is paid, the team places you in a class of your program. An email tells you which one, its days and hours, and the date of the first session.",
        "one_at_a_time": "One program at a time: if you already follow one, the next starts in a class that begins about {days} days after the first one ends.",
        "course": "Sessions take place every week, on your class's days and hours, online or on site. Online, your personal link to each session comes by email before it.",
        "course_after": "After each session, a few questions on what was seen are sent to you: your answers are graded and the corrections come back to you.",
        "course_help": "While your class is running, your questions about the course go to your professor, who answers you; the course files are sent to you when you ask, once the team has opened their sharing for your class.",
        "level": "Once the first month is paid, you also get a short level check, so your professor knows where to start.",
        "you": "For you:",
        "in": "“{program}”: you are registered.",
        "owes": "“{program}”: {left} DT is still to pay.",
        "paused": "“{program}”: your access is paused until it is paid ({left} DT).",
        "paid": "“{program}”: your payments are up to date.",
        "class_soon": "“{program}”: you are in the class {name}, which starts on {date}.",
        "class_now": "“{program}”: you are in the class {name}, running (week {week}).",
        "class_done": "“{program}”: your class {name} has ended.",
        "class_wait_pay": "“{program}”: you are placed in a class as soon as the first month is paid.",
        "class_wait": "“{program}”: your payment is received, your place in a class is being found (one program at a time).",
        "schedule": "Your class {name}: {schedule}, {mode}.",
        "online": "online", "onsite": "on site", "mixed": "online and on site",
    },
    "ar": {
        "registration": ("يتم التسجيل في ثلاث مراحل: 1. تملأ استمارة التسجيل: {form}؛ 2. يصلنا تسجيلك وتصلك رسالة ترحيب، ثم تذكير واحد فقط بالدفع؛ "
                         "3. بمجرد دفع الشهر الأول، توضع في قسم ويصلك بريد يخبرك به وبموعد بدايته."),
        "payment": "سعر التكوين سعر شهري: يُدفع كل شهر قبل بدايته (الشهر الأول للدخول إلى قسم)، ويمكنك دفع عدة أشهر مسبقا.",
        "ways_rib": "يمكنك الدفع بتحويل بنكي إلى حساب المركز (RIB: {ribs}).",
        "ways_phone": "لمعرفة طريقة الدفع، اتصل بنا على {phone}.",
        "ways_none": "يعلمك الفريق بطريقة الدفع.",
        "receipt": "بعد الدفع، أرسل لنا صورة الوصل أو ملف PDF، بالبريد أو على واتساب: يُقرأ ثم يؤكد الفريق دفعك.",
        "remind": "قبل كل شهر جديد بـ{days} أيام، يصلك تذكير.",
        "pause": "الشهر غير المدفوع بعد {days} أيام من بدايته يوقف وصولك مؤقتا (روابط الحصص والملفات والأسئلة عن الدرس) حتى الدفع.",
        "placement": "بمجرد دفع الشهر الأول، توضع في قسم من تكوينك: قسم مفتوح، أو قسم جديد يُفتح لك. يصلك بريد يخبرك به وبأيامه وساعاته وبموعد الحصة الأولى.",
        "placement_team": "بمجرد دفع الشهر الأول، يضعك الفريق في قسم من تكوينك. يصلك بريد يخبرك به وبأيامه وساعاته وبموعد الحصة الأولى.",
        "one_at_a_time": "تكوين واحد في كل مرة: إن كنت تتابع تكوينا، يبدأ التالي في قسم ينطلق بعد حوالي {days} أيام من نهاية الأول.",
        "course": "تجري الحصص كل أسبوع في أيام قسمك وساعاته، عن بعد أو حضوريا. عن بعد، يصلك رابطك الشخصي لكل حصة بالبريد قبلها.",
        "course_after": "بعد كل حصة، تصلك بعض الأسئلة عمّا دُرس: تُصحَّح إجاباتك ويصلك التصحيح.",
        "course_help": "ما دام قسمك جاريا، تذهب أسئلتك عن الدرس إلى مكوّنك الذي يجيبك؛ وتُرسل إليك ملفات الدرس عند طلبها، متى فتح الفريق مشاركتها لقسمك.",
        "level": "بعد دفع الشهر الأول، يصلك أيضا اختبار مستوى قصير، ليعرف مكوّنك من أين يبدأ.",
        "you": "بالنسبة لك:",
        "in": "«{program}»: أنت مسجّل فيه.",
        "owes": "«{program}»: بقي عليك {left} دينار.",
        "paused": "«{program}»: وصولك موقوف مؤقتا حتى الدفع ({left} دينار).",
        "paid": "«{program}»: مدفوعاتك محيّنة.",
        "class_soon": "«{program}»: أنت في القسم {name}، الذي يبدأ يوم {date}.",
        "class_now": "«{program}»: أنت في القسم {name}، الجاري حاليا (الأسبوع {week}).",
        "class_done": "«{program}»: انتهى قسمك {name}.",
        "class_wait_pay": "«{program}»: توضع في قسم بمجرد دفع الشهر الأول.",
        "class_wait": "«{program}»: وصل دفعك، ويجري إيجاد مكان لك في قسم (تكوين واحد في كل مرة).",
        "schedule": "قسمك {name}: {schedule}، {mode}.",
        "online": "عن بعد", "onsite": "حضوريا", "mixed": "عن بعد وحضوريا",
    },
    "tn": {
        "registration": ("El inscription fi 3 étapes: 1. ta3mer el formulaire mta3 el inscription: {form}; 2. el inscription mte3ek tousselna, "
                         "yjik message de bienvenue, ba3d rappel wa7ed bark lel khlas; 3. ki tkhalles awel chhar, t7ottek fi classe w yjik email "
                         "y9oullek anahi w wa9tech tebda."),
        "payment": "Soum el formation soum chhar: kol chhar tkhalsou 9bal ma yebda (awel chhar bech tod5ol lel classe), w tnajjem tkhalles barcha chhour 9bal.",
        "ways_rib": "Tnajjem tkhalles b virement 3al compte mta3 el centre (RIB: {ribs}).",
        "ways_phone": "Bech ta3ref kifech tkhalles, kallemna 3al {phone}.",
        "ways_none": "El équipe t9ollek kifech tkhalles.",
        "receipt": "Ba3d ma tkhalles, ab3athelna taswira wala PDF mta3 el reçu, b email wala 3al WhatsApp: yet9ra w ba3d el équipe t2akked el khlas.",
        "remind": "{days} ayem 9bal kol chhar jdid, yjik rappel.",
        "pause": "Chhar ma tkhallasch ba3d {days} ayem men bdeytou yo9ef el accès mte3ek (les liens mta3 el séances, el fichiers w el as2la 3al cours) 7atta tkhalles.",
        "placement": "Ki tkhalles awel chhar, t7ottek fi classe mta3 el formation mte3ek: classe ma7loula, wala classe jdida net7allelek. Yjik email y9oullek anahi, el ayem w el swaye3, w nhar awel séance.",
        "placement_team": "Ki tkhalles awel chhar, el équipe t7ottek fi classe mta3 el formation mte3ek. Yjik email y9oullek anahi, el ayem w el swaye3, w nhar awel séance.",
        "one_at_a_time": "Formation wa7da fi wa9t wa7ed: ken 9a3ed tetba3 wa7da, ejjeya tebda fi classe tebda 9rib {days} ayem ba3d ma tekmel el loula.",
        "course": "El séances kol jem3a, fi ayem w swaye3 el classe mte3ek, en ligne wala sur place. En ligne, el lien mte3ek l kol séance yjik b email 9balha.",
        "course_after": "Ba3d kol séance, yjiwek chwaya as2la 3la elli t9ra: el ajwba tet9ayem w el correction tarja3lek.",
        "course_help": "Ma dem el classe mte3ek ma zelet temchi, el as2la mte3ek 3al cours yemchiw lel formateur mte3ek w yjewbek; el fichiers mta3 el cours yjiwek ki tetlobhom, ki el équipe t7ell el partage mte3hom lel classe mte3ek.",
        "level": "Ba3d ma tkhalles awel chhar, yjik zeda test de niveau sghir, bech el formateur ya3ref mnin yebda.",
        "you": "Bennesba lik:",
        "in": "« {program} »: enti msajjel fiha.",
        "owes": "« {program} »: ba9ilek {left} DT tkhalsou.",
        "paused": "« {program} »: el accès mte3ek wa9ef 7atta tkhalles ({left} DT).",
        "paid": "« {program} »: el khlas mte3ek mriguel.",
        "class_soon": "« {program} »: enti fi classe {name}, tebda nhar {date}.",
        "class_now": "« {program} »: enti fi classe {name}, 9a3da temchi (jem3a {week}).",
        "class_done": "« {program} »: el classe mte3ek {name} kemlet.",
        "class_wait_pay": "« {program} »: t7ottek fi classe ki tkhalles awel chhar.",
        "class_wait": "« {program} »: el khlas mte3ek wsel, w 9a3din nlawjoulek 3la blasa fi classe (formation wa7da fi wa9t wa7ed).",
        "schedule": "El classe mte3ek {name}: {schedule}, {mode}.",
        "online": "en ligne", "onsite": "sur place", "mixed": "en ligne w sur place",
    },
}
_DAYS = {"ar": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
         "tn": ["l'thnin", "thletha", "larb3a", "lekhmis", "jem3a", "sebt", "a7ad"]}
_EVERY = {"ar": "كل {days}", "tn": "kol {days}"}


def _money(value) -> str:
    return f"{float(value or 0):,.0f}".replace(",", " ")


def _date(value, lang: str) -> str:
    from app.services.schedule_utils import format_date_en, format_date_fr

    if value is None:
        return "?"
    return format_date_en(value) if lang == "en" else format_date_fr(value) if lang == "fr" else f"{value:%d/%m/%Y}"


def _schedule(group, lang: str) -> str:
    from app.services.schedule_utils import describe_schedule_en, describe_schedule_fr, parse_days

    if lang == "en":
        return describe_schedule_en(group)
    if lang == "fr":
        return describe_schedule_fr(group)
    days = parse_days(getattr(group, "days_of_week", None))
    parts = [_EVERY[lang].format(days=", ".join(_DAYS[lang][day] for day in days))] if days else []
    if group.start_time and group.end_time:
        parts.append(f"{group.start_time:%H:%M}–{group.end_time:%H:%M}")
    return " ".join(parts) or "?"


def _mode(group, registration, say: dict) -> str:
    way = (getattr(group, "delivery_mode", None) or getattr(registration, "delivery_mode", None) or "online").lower()
    return say["mixed"] if way == "mixed" else say["onsite"] if way == "onsite" else say["online"]


def paragraphs(db: Session, found: list[str], lang: str) -> list[str]:
    """The general sentences of each topic asked, in its language, filled from the settings."""
    from app.services import registration_form
    from app.services.enrollment_service import gap_days
    from app.services.settings_service import get_settings

    say = _SAY[lang if lang in LANGS else "fr"]
    settings = get_settings(db)
    lines = []
    for topic in found:
        if topic == "registration":
            lines.append(say["registration"].format(form=registration_form.url(db)))
        elif topic == "payment":
            ribs = " / ".join(line.strip() for line in (getattr(settings, "centre_ribs", None) or "").splitlines() if line.strip())
            phone = (getattr(settings, "centre_phone", None) or getattr(settings, "centre_whatsapp", None) or "").strip()
            ways = say["ways_rib"].format(ribs=ribs) if ribs else say["ways_phone"].format(phone=phone) if phone else say["ways_none"]
            text = [say["payment"], ways, say["receipt"]]
            remind = getattr(settings, "month_remind_days", None)
            remind = 5 if remind is None else max(0, min(30, remind))
            if remind:
                text.append(say["remind"].format(days=remind))
            if getattr(settings, "month_pause_on", True) is not False:
                grace = getattr(settings, "month_grace_days", None)
                text.append(say["pause"].format(days=3 if grace is None else max(0, min(30, grace))))
            lines.append(" ".join(text))
        elif topic == "placement":
            first = say["placement"] if getattr(settings, "auto_create_class_on_payment", True) is not False else say["placement_team"]
            lines.append(" ".join([first, say["one_at_a_time"].format(days=gap_days(settings)), say["level"]]))
        elif topic == "course":
            lines.append(" ".join([say["course"], say["course_after"], say["course_help"]]))
    return lines


def personal(db: Session, candidate, found: list[str], lang: str) -> list[str]:
    """Where this candidate is in what they asked: their payment, their class, its days and hours (from their records)."""
    from app.models.classgroup import ClassStatus
    from app.models.registration import RegistrationStatus
    from app.services import monthly
    from app.services.schedule_utils import class_start_dt

    if candidate is None:
        return []
    say = _SAY[lang if lang in LANGS else "fr"]
    rows = [item for item in candidate.registrations if item.status != RegistrationStatus.CANCELLED][:3]
    lines = []
    for registration in rows:
        program = registration.program_name or "?"
        group = registration.class_group
        left = _money(registration.remaining_amount)
        if "registration" in found and not ({"payment", "placement"} & set(found)):
            lines.append(say["in"].format(program=program))
        if "payment" in found:
            lines.append(say["paused"].format(program=program, left=left) if monthly.paused(registration)
                         else say["owes"].format(program=program, left=left) if (registration.remaining_amount or 0) > 0.01
                         else say["paid"].format(program=program))
        if {"placement", "registration"} & set(found) or ("course" in found and group is None):
            if group is None:
                lines.append(say["class_wait_pay"].format(program=program) if (registration.remaining_amount or 0) > 0.01
                             else say["class_wait"].format(program=program))
            elif group.status == ClassStatus.COMPLETED:
                lines.append(say["class_done"].format(program=program, name=group.name))
            elif group.status == ClassStatus.ONGOING:
                lines.append(say["class_now"].format(program=program, name=group.name, week=max(1, group.current_week or 1)))
            else:
                lines.append(say["class_soon"].format(program=program, name=group.name, date=_date(class_start_dt(group), lang)))
        if "course" in found and group is not None and group.status != ClassStatus.COMPLETED:
            lines.append(say["schedule"].format(name=group.name, schedule=_schedule(group, lang), mode=_mode(group, registration, say)))
    lines = list(dict.fromkeys(lines))
    return [say["you"], *lines] if lines else []


def left_over(text: str, found: list[str], *, register_form: bool = False) -> list[str]:
    """The concepts the message asks that these topics do not answer (a trainer's name, a certificate, a refund…)."""
    from app.services import derja, knowledge_service

    tokens = knowledge_service.tokenize(f"{text} {derja.to_french(text or '')}")
    covered = concepts(found) | ({"_register"} if register_form else set())
    return sorted(token for token in tokens if token.startswith("_") and token not in covered)


def answer(db: Session, text: str, lang: str | None = None, *, candidate=None, register_form: bool = False) -> dict | None:
    """{"text", "lang", "topics", "left"}: how the things asked work, then (for a candidate) where they are in them.
    None when the message asks nothing of this. `register_form`: they also ask how to register (the form's link)."""
    from app.services import registration_form

    found = topics(text)
    if not found:
        return None
    lang = lang if lang in LANGS else language_of(text)
    lines = paragraphs(db, found, lang)
    if register_form and "registration" not in found:
        lines.insert(0, registration_form.reply(db, "en" if lang == "en" else "fr") if lang in ("fr", "en")
                     else _SAY[lang]["registration"].format(form=registration_form.url(db)))
    lines += personal(db, candidate, found, lang)
    return {"text": "\n\n".join(lines), "lang": lang, "topics": found, "left": left_over(text, found, register_form=register_form)}

"""What is new and how to test it, and how to test every functionality (System › Control room): each test is a few steps
with the page to open, what you should see, and whether it sends something to a person (then use a test candidate with
your own email and phone). The admin marks each one "It works" or "Problem" (with what), kept in `test_marks`.

The texts are written by hand in English, French and Arabic, side by side; the page shows the language it is in.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.services import ui_words


def L(en: str, fr: str, ar: str) -> dict:
    return {"en": en, "fr": fr, "ar": ar}


def say(text) -> str:
    if isinstance(text, dict):
        return text.get(ui_words.language()) or text["en"]
    return text or ""


# ------------------------------------------------------------------
# What is new, newest first
# ------------------------------------------------------------------

NEWS = [
    {"date": "2026-11-25", "title": L("The test copy: everything testable without your data", "La copie de test : tout se teste sans vos données",
                                      "نسخة التجربة: كل شيء يُجرَّب دون بياناتك"),
     "items": [
         {"key": "new:test-copy", "url": "/system/test-copy", "sends": False,
          "title": L("Open the test copy", "Ouvrir la copie de test", "افتح نسخة التجربة"),
          "steps": [L("System › Control room › “Test without your data: the test copy”, then “Start the test copy”. When it is ready, open it and sign in with your own email and password.",
                      "Système › Salle de contrôle › « Tester sans vos données : la copie de test », puis « Démarrer la copie de test ». Quand elle est prête, ouvrez-la et connectez-vous avec votre email et votre mot de passe.",
                      "النظام › غرفة التحكم › «جرّب دون بياناتك: نسخة التجربة»، ثم «شغّل نسخة التجربة». وعندما تجهز افتحها وادخل ببريدك وكلمة مرورك.")],
          "expect": L("A green bar on every page: “Test copy · A sample centre. Nothing it sends leaves this computer.” Programs, professors, 5 classes and their candidates are there; your real data is not.",
                      "Une barre verte sur chaque page : « Copie de test · Un centre d'exemple. Rien de ce qu'elle envoie ne quitte cet ordinateur. » Formations, formateurs, 5 classes et leurs candidats sont là ; vos vraies données non.",
                      "شريط أخضر في كل صفحة: «نسخة التجربة · مركز نموذجي. لا شيء مما ترسله يغادر هذا الحاسوب.» البرامج والمكوّنون و5 أقسام ومترشحوها موجودون؛ أما بياناتك الحقيقية فلا.")},
         {"key": "new:test-copy-write", "url": "/test-copy", "sends": False,
          "title": L("Write as a candidate, on WhatsApp", "Écrire comme un candidat, sur WhatsApp", "اكتب كمترشح، على واتساب"),
          "steps": [L("In the test copy, Test copy › Write as: Lina Mansour, WhatsApp, “kifech nkhallas ?”, then send.",
                      "Dans la copie de test, Copie de test › Écrire comme : Lina Mansour, WhatsApp, « kifech nkhallas ? », puis envoyez.",
                      "في نسخة التجربة، نسخة التجربة › اكتب كـ: لينا منصور، واتساب، «kifech nkhallas ?»، ثم أرسل.")],
          "expect": L("In a few seconds “What it sent” shows the WhatsApp answer to her number, in Tunisian, with how paying works and where she stands. Her conversation is in the Inbox, marked WhatsApp.",
                      "En quelques secondes « Ce qu'elle a envoyé » montre la réponse WhatsApp à son numéro, en tunisien, avec comment se fait le paiement et où elle en est. Sa conversation est dans la boîte de réception, marquée WhatsApp.",
                      "خلال ثوان تُظهر «ما أرسلته» الرد على واتساب إلى رقمها، بالتونسي، مع طريقة الدفع ووضعها. ومحادثتها في صندوق الوارد، مُعلَّمة بواتساب.")},
         {"key": "new:test-copy-try", "url": "/system/control#tests", "sends": False,
          "title": L("Every test, tried in the test copy", "Chaque test, essayé dans la copie de test", "كل اختبار، يُجرَّب في نسخة التجربة"),
          "steps": [L("In the test copy, System › Control room › Test everything: open a test, press “Try it here”.",
                      "Dans la copie de test, Système › Salle de contrôle › Tout tester : ouvrez un test, appuyez sur « L'essayer ici ».",
                      "في نسخة التجربة، النظام › غرفة التحكم › جرّب كل شيء: افتح اختبارا واضغط «جرّبه هنا».")],
          "expect": L("The test's steps, with who writes, the way and the message already filled in. “Run the automatic work now” makes the reminders due today go at once.",
                      "Les étapes du test, avec qui écrit, le moyen et le message déjà remplis. « Lancer le travail automatique maintenant » fait partir aussitôt les rappels dus aujourd'hui.",
                      "خطوات الاختبار، ومن يكتب والطريقة والرسالة معبّأة مسبقا. و«شغّل العمل التلقائي الآن» يرسل فورا التذكيرات المستحقة اليوم.")},
         {"key": "new:register-whatsapp", "url": "/test-copy", "sends": True,
          "title": L("Somebody not registered asks for a place on WhatsApp", "Quelqu'un de non inscrit demande une place sur WhatsApp", "شخص غير مسجّل يطلب مكانا على واتساب"),
          "steps": [L("Write as Nadia Visiteuse, WhatsApp: “Bonjour, je veux m'inscrire à la formation Python”.",
                      "Écrivez comme Nadia Visiteuse, WhatsApp : « Bonjour, je veux m'inscrire à la formation Python ».",
                      "اكتب كـ«نادية الزائرة»، واتساب: «Bonjour, je veux m'inscrire à la formation Python».")],
          "expect": L("She gets the registration form's link on WhatsApp. The bell shows “Asks to register: Python” with her number and one button, “Add them in Python”, that opens the form filled with her name, number and program.",
                      "Elle reçoit le lien du formulaire d'inscription sur WhatsApp. La cloche montre « Demande à s'inscrire : Python » avec son numéro et un bouton, « L'ajouter à Python », qui ouvre le formulaire rempli avec son nom, son numéro et sa formation.",
                      "يصلها رابط استمارة التسجيل على واتساب. ويُظهر الجرس «يطلب التسجيل: Python» مع رقمها وزر واحد «أضفه في Python» يفتح الاستمارة معبّأة باسمها ورقمها وبرنامجها.")},
     ]},
    {"date": "2026-11-24", "title": L("Registrations and how things work by email; course questions and files under your control; the second program",
                                      "Inscriptions et fonctionnement par email ; questions et fichiers du cours sous votre contrôle ; la deuxième formation",
                                      "التسجيل وطريقة العمل بالبريد؛ أسئلة الدرس وملفاته تحت مراقبتك؛ البرنامج الثاني"),
     "items": [
         {"key": "new:how-it-works", "url": "/inbox", "sends": True,
          "title": L("How things work, answered when asked", "Le fonctionnement, expliqué quand on le demande", "طريقة العمل، تُشرح عند السؤال"),
          "steps": [L("From a test candidate's email, write: “Bonjour, comment se fait le paiement ?”, then “Comment se passe l'affectation dans les classes ?”.",
                      "Depuis l'email d'un candidat de test, écrivez : « Bonjour, comment se fait le paiement ? », puis « Comment se passe l'affectation dans les classes ? ».",
                      "من بريد مترشح التجربة، اكتب: «Bonjour, comment se fait le paiement ?» ثم «Comment se passe l'affectation dans les classes ?».")],
          "expect": L("Each is answered alone with the centre's rules (a price per month, your bank details, the receipt to send, the reminder and pause days; placed once the first month is paid, one program at a time), then “Pour vous :” with where they are.",
                      "Chacune reçoit seule les règles du centre (un prix par mois, votre RIB, le reçu à envoyer, les jours de rappel et de pause ; placé une fois le premier mois réglé, une formation à la fois), puis « Pour vous : » avec où il en est.",
                      "تتلقى كل رسالة وحدها قواعد المركز (سعر شهري، حسابك البنكي، الوصل الذي يُرسل، أيام التذكير والإيقاف؛ الوضع في قسم بعد دفع الشهر الأول، برنامج واحد في كل مرة)، ثم «Pour vous :» مع وضعه.")},
         {"key": "new:register-request", "url": "/inbox", "sends": True,
          "title": L("A candidate asks to register in another program", "Un candidat demande à s'inscrire à une autre formation", "مترشح يطلب التسجيل في برنامج آخر"),
          "steps": [L("As a test candidate, write: “Je voudrais m'inscrire aussi à la formation …” with a program they do not follow.",
                      "En tant que candidat de test, écrivez : « Je voudrais m'inscrire aussi à la formation … » avec une formation qu'il ne suit pas.",
                      "بصفتك مترشح التجربة، اكتب: «Je voudrais m'inscrire aussi à la formation …» مع برنامج لا يتابعه.")],
          "expect": L("They are told it is passed on, with its price. The bell shows “Asks to register” with one button, “Register them in …”.",
                      "On lui dit que c'est transmis, avec le prix. La cloche montre « Demande à s'inscrire » avec un bouton, « L'inscrire à … ».",
                      "يُقال له إن الطلب أُحيل، مع السعر. ويظهر في الجرس «يطلب التسجيل» مع زر واحد «سجّله في …».")},
         {"key": "new:course-question-running", "url": "/inbox", "sends": True,
          "title": L("Course questions only from a class in progress", "Les questions sur le cours seulement d'une classe en cours", "أسئلة الدرس فقط من قسم جارٍ"),
          "steps": [L("From a candidate whose class has not started, write: “Quelle est la différence entre une liste et un tuple ?”. Then the same from a candidate of a running class whose week has notes or files.",
                      "Depuis un candidat dont la classe n'a pas commencé, écrivez : « Quelle est la différence entre une liste et un tuple ? ». Puis la même chose depuis un candidat d'une classe en cours dont la semaine a des notes ou des fichiers.",
                      "من مترشح لم يبدأ قسمه، اكتب: «Quelle est la différence entre une liste et un tuple ?». ثم الشيء نفسه من مترشح في قسم جارٍ لأسبوعه ملاحظات أو ملفات.")],
          "expect": L("The first is told when their class starts, and nothing goes to a professor. The second goes to the professor, and the candidate gets, meanwhile, the passage of their own course that speaks of it.",
                      "Le premier apprend quand sa classe commence, et rien ne part à un formateur. Le second part au formateur, et le candidat reçoit en attendant le passage de son propre cours qui en parle.",
                      "يُخبَر الأول بموعد بداية قسمه، ولا يُرسل شيء إلى مكوّن. ويذهب الثاني إلى المكوّن، ويتلقى المترشح في الأثناء المقطع الذي يتحدث عن ذلك من درسه.")},
         {"key": "new:files-switch", "url": "/classes", "sends": True,
          "title": L("The course files, only once you allow them", "Les fichiers du cours, seulement une fois autorisés", "ملفات الدرس، فقط بعد أن تسمح بها"),
          "steps": [L("Open a running class › Course: the switch is at the top. As one of its candidates, ask: “Envoyez-moi le support de la semaine 1”.",
                      "Ouvrez une classe en cours › Cours : le bouton est en haut. En tant que l'un de ses candidats, demandez : « Envoyez-moi le support de la semaine 1 ».",
                      "افتح قسما جاريا › الدرس: الزر في الأعلى. وبصفتك أحد مترشحيه، اطلب: «Envoyez-moi le support de la semaine 1».")],
          "expect": L("Until you allow them, the request waits, the candidate is told so, and the bell offers “Allow the files for …”. Once allowed, the waiting request goes with the file, and the professor can attach a file to an answer.",
                      "Tant que vous ne les autorisez pas, la demande attend, le candidat le sait, et la cloche propose « Autoriser les fichiers pour … ». Une fois autorisé, la demande en attente part avec le fichier, et le formateur peut joindre un fichier à une réponse.",
                      "ما دمت لم تسمح بها، ينتظر الطلب ويُخبَر المترشح، ويقترح الجرس «اسمح بالملفات لـ…». وبعد السماح، يُرسل الطلب المنتظر مع الملف، ويمكن للمكوّن إرفاق ملف بإجابة.")},
         {"key": "new:held-class-end", "url": "/classes", "sends": False,
          "title": L("Held until their class ends, then a class added", "En attente jusqu'à la fin de sa classe, puis une classe ajoutée", "في الانتظار حتى نهاية قسمه، ثم يُضاف قسم"),
          "steps": [L("With automatic classes off (Settings › Classes), record a payment for a second program of a candidate who follows a class. Then end that class (its page › Mark completed).",
                      "Avec les classes automatiques désactivées (Paramètres › Classes), enregistrez le paiement d'une deuxième formation d'un candidat qui suit une classe. Puis terminez cette classe (sa page › Marquer comme terminée).",
                      "مع إيقاف الأقسام الآلية (الإعدادات › الأقسام)، سجّل دفع برنامج ثانٍ لمترشح يتابع قسما. ثم أنهِ ذلك القسم (صفحته › تعليمه كمكتمل).")],
          "expect": L("First “Waits for their current class to end”. Within a minute of the end, “Their first class ended · placed in a class”: a class of the new program is added for them if none is open.",
                      "D'abord « Attend la fin de sa classe actuelle ». Dans la minute qui suit la fin, « Leur première classe est terminée · placé dans une classe » : une classe de la nouvelle formation est ajoutée pour lui si aucune n'est ouverte.",
                      "أولا «ينتظر نهاية قسمه الحالي». وخلال دقيقة من النهاية «انتهى قسمه الأول · وُضع في قسم»: يُضاف له قسم من البرنامج الجديد إن لم يكن هناك قسم مفتوح.")},
         {"key": "new:next-start-calendar", "url": "/candidate/all", "sends": True,
          "title": L("The calendar: which month the second program starts", "Le calendrier : le mois où commence la deuxième formation", "الرزنامة: الشهر الذي يبدأ فيه البرنامج الثاني"),
          "steps": [L("Record a payment for a second program of a candidate in the first month of a program paid month by month. Open the link of the email “Une formation après l'autre”.",
                      "Enregistrez le paiement d'une deuxième formation d'un candidat dans le premier mois d'une formation payée au mois. Ouvrez le lien de l'email « Une formation après l'autre ».",
                      "سجّل دفع برنامج ثانٍ لمترشح في الشهر الأول من برنامج يُدفع شهريا. افتح رابط البريد «Une formation après l'autre».")],
          "expect": L("The months of the program they follow, and for each one the month the new one starts. Stopping after month 1 moves them to a class starting then (nothing more owed after it); keeping it whole puts them back after its end. You are told.",
                      "Les mois de la formation qu'il suit, et pour chacun le mois où commence la nouvelle. S'arrêter après le mois 1 le place dans une classe qui commence alors (plus rien à payer ensuite) ; la garder entière le remet après sa fin. Vous êtes prévenu.",
                      "أشهر البرنامج الذي يتابعه، ولكل منها الشهر الذي يبدأ فيه الجديد. التوقف بعد الشهر الأول ينقله إلى قسم يبدأ حينها (ولا شيء يُدفع بعده)؛ ومواصلته كاملا يعيده إلى ما بعد نهايته. وتُعلَم بذلك.")},
     ]},
    {"date": "2026-11-24", "title": L("A professor writes they will be away; what professors see about their candidates",
                                      "Un formateur écrit qu'il sera absent ; ce que les formateurs voient de leurs candidats",
                                      "مكوّن يكتب أنه سيغيب؛ وما يراه المكوّنون عن مترشحيهم"),
     "items": [
         {"key": "new:absence-message", "url": "/inbox/team", "sends": True,
          "title": L("An absence written in a message", "Une absence écrite dans un message", "غياب مكتوب في رسالة"),
          "steps": [L("From your test professor's phone or email, write to the centre: “Je ne pourrai pas venir demain, je suis malade.”",
                      "Depuis le téléphone ou l'email de votre formateur de test, écrivez au centre : « Je ne pourrai pas venir demain, je suis malade. »",
                      "من هاتف مكوّن التجربة أو بريده، اكتب للمركز: «لن أستطيع الحضور غدا، أنا مريض.»"),
                    L("Open Inbox › Team on their conversation, then Professors › Absences.",
                      "Ouvrez Boîte de réception › Équipe sur sa conversation, puis Formateurs › Absences.",
                      "افتح صندوق الوارد › الفريق على محادثته، ثم المكوّنون › الغيابات.")],
          "expect": L("Under their message: “An absence read in this message”, tomorrow, who is free to replace them, Accept and Refuse. They got “Bien reçu” on the same way. On Professors › Absences: their words and “Not these days? Correct them”.",
                      "Sous son message : « Une absence lue dans ce message », demain, qui est libre pour le remplacer, Accepter et Refuser. Il a reçu « Bien reçu » par le même moyen. Dans Formateurs › Absences : ses mots et « Pas ces jours-là ? Corrigez-les ».",
                      "تحت رسالته: «غياب قُرئ في هذه الرسالة»، غدا، ومن هو متاح لتعويضه، مع قبول ورفض. وصله «وصلتنا رسالتك» بالطريقة نفسها. وفي المكوّنون › الغيابات: كلماته و«ليست هذه الأيام؟ صحّحها».")},
         {"key": "new:absence-no-day", "url": "/inbox/team", "sends": True,
          "title": L("No day said, or they come after all", "Pas de jour, ou il vient finalement", "دون يوم، أو سيحضر في النهاية"),
          "steps": [L("As the professor, write “Je serai absent”, then answer the question with “jeudi”.",
                      "En tant que formateur, écrivez « Je serai absent », puis répondez à la question par « jeudi ».",
                      "بصفتك المكوّن اكتب «سأتغيب»، ثم أجب عن السؤال بـ«الخميس»."),
                    L("Then write “Finalement je serai là”.", "Puis écrivez « Finalement je serai là ».", "ثم اكتب «في النهاية سأحضر».")],
          "expect": L("First they are asked which day; Thursday then makes the request. “Finalement je serai là” takes it back, and you are told.",
                      "D'abord on lui demande quel jour ; jeudi fait alors la demande. « Finalement je serai là » la retire, et vous êtes prévenu.",
                      "يُسأل أولا عن اليوم، ثم يصنع «الخميس» الطلب. و«في النهاية سأحضر» يسحبه، وتُعلَم بذلك.")},
         {"key": "new:professor-sees", "url": "/professors#sees", "sends": False,
          "title": L("What professors see about their candidates", "Ce que les formateurs voient de leurs candidats", "ما يراه المكوّنون عن مترشحيهم"),
          "steps": [L("On Professors › What they see, keep “Learning and profile” for everyone, and give your test professor “Email and phone” too (their own choice).",
                      "Dans Formateurs › Ce qu'ils voient, gardez « Apprentissage et profil » pour tous, et donnez aussi « Email et téléphone » à votre formateur de test (son propre choix).",
                      "في المكوّنون › ما يرونه، أبق «التعلّم والملف» للجميع، وأعط مكوّن التجربة «البريد والهاتف» أيضا (اختياره الخاص)."),
                    L("Press “See the application as” on them, open My candidates, then one candidate.",
                      "Appuyez sur « Voir l'application comme » sur lui, ouvrez Mes candidats, puis un candidat.",
                      "اضغط «شاهد التطبيق كما يراه» عليه، وافتح «مترشحيّ» ثم مترشحا.")],
          "expect": L("Their candidates only, with the level check and weekly results; the file shows the email, and “Kept by the admin” lists what you did not open. With “Names only”, the course page hides each one's result.",
                      "Seulement ses candidats, avec le test de niveau et les résultats de la semaine ; la fiche montre l'email, et « Gardé par l'administrateur » liste ce que vous n'avez pas ouvert. Avec « Les noms seulement », la page du cours cache le résultat de chacun.",
                      "مترشحوه فقط، مع اختبار المستوى والنتائج الأسبوعية؛ يُظهر الملف البريد، و«يحتفظ به المدير» يعدّد ما لم تفتحه. ومع «الأسماء فقط» تخفي صفحة الدرس نتيجة كل واحد.")},
     ]},
    {"date": "2026-11-23", "title": L("One person, more than one role; the rating QR code sent from the class",
                                      "Une personne, plusieurs rôles ; le QR code de la séance envoyé depuis la classe",
                                      "شخص واحد بأكثر من دور؛ ورمز QR للحصة يُرسل من صفحة القسم"),
     "items": [
         {"key": "new:multi-role", "url": "/settings/team", "sends": False,
          "title": L("A professor who is also given other parts", "Un formateur à qui on ouvre aussi d'autres parties", "مكوّن تُفتح له أجزاء أخرى أيضا"),
          "steps": [L("On Team and access, open your test professor's card: give Candidates “Can look” and Inbox “Can change”, then save.",
                      "Dans Équipe et accès, ouvrez la carte de votre formateur de test : donnez Candidats « Peut regarder » et Boîte de réception « Peut changer », puis enregistrez.",
                      "في «الفريق والدخول» افتح بطاقة مكوّن التجربة: أعطه المترشحين «يمكنه النظر» وصندوق الوارد «يمكنه التغيير» ثم احفظ."),
                    L("Press “See the application as” on them.", "Appuyez sur « Voir l'application comme » sur lui.", "اضغط «شاهد التطبيق كما يراه» عليه.")],
          "expect": L("Their menu: My classes, My space, My profile, Messages, then “Also given to you”: Candidates (an eye: look only) and Inbox. Their chips say Professor and Team member.",
                      "Son menu : Mes classes, Mon espace, Mon profil, Messages, puis « Aussi ouvert pour vous » : Candidats (un œil : regarder seulement) et Boîte de réception. Ses pastilles disent Formateur et Membre de l'équipe.",
                      "قائمته: أقسامي، فضائي، ملفي، الرسائل، ثم «مفتوح لك أيضا»: المترشحون (عين: للنظر فقط) وصندوق الوارد. وتقول شاراته: مكوّن وعضو الفريق.")},
         {"key": "new:teaches-too", "url": "/settings/team", "sends": False,
          "title": L("An admin or a team member who also teaches", "Un administrateur ou un membre de l'équipe qui enseigne aussi", "مدير أو عضو فريق يدرّس أيضا"),
          "steps": [L("On a team member's card, choose a professor in “They also teach” and press “Link to this professor”.",
                      "Sur la carte d'un membre de l'équipe, choisissez un formateur dans « Il enseigne aussi » et appuyez sur « Lier à ce formateur ».",
                      "في بطاقة عضو فريق اختر مكوّنا في «يدرّس أيضا» واضغط «اربطه بهذا المكوّن»."),
                    L("Or on a professor's card, press “Make an admin too (keeps their classes)”.",
                      "Ou sur la carte d'un formateur, appuyez sur « En faire aussi un administrateur (garde ses classes) ».",
                      "أو في بطاقة مكوّن اضغط «اجعله مديرا أيضا (يحتفظ بأقسامه)».")],
          "expect": L("The team member keeps their parts and gets My classes; the admin gets “My teaching” in the menu. Removing the professor later keeps the account and its other roles.",
                      "Le membre de l'équipe garde ses parties et reçoit Mes classes ; l'administrateur reçoit « Mon enseignement » dans le menu. Supprimer le formateur plus tard garde le compte et ses autres rôles.",
                      "يحتفظ عضو الفريق بأجزائه ويحصل على «أقسامي»؛ ويحصل المدير على «تدريسي» في القائمة. وحذف المكوّن لاحقا يُبقي الحساب وأدواره الأخرى.")},
         {"key": "new:rating-now", "url": "/classes/", "sends": True,
          "title": L("The rating QR code, now, from the class's page", "Le QR code pour noter la séance, maintenant, depuis la classe", "رمز QR لتقييم الحصة الآن من صفحة القسم"),
          "steps": [L("Open your test class once its session of today has ended.", "Ouvrez votre classe de test une fois sa séance du jour terminée.",
                      "افتح قسم التجربة بعد انتهاء حصة اليوم."),
                    L("In “How each session went”, press “Send the rating QR code of the last session now”, then scan the code with your phone.",
                      "Dans « Comment s'est passée chaque séance », appuyez sur « Envoyer maintenant le QR code pour noter la dernière séance », puis scannez le code avec votre téléphone.",
                      "في «كيف مرت كل حصة» اضغط «أرسل الآن رمز QR لتقييم آخر حصة» ثم امسح الرمز بهاتفك.")],
          "expect": L("Your test candidate gets the QR code at once (even with the automatic card off); after the stars, the session's stars show on the class's page.",
                      "Votre candidat de test reçoit le QR code tout de suite (même carte automatique éteinte) ; après les étoiles, celles de la séance s'affichent sur la page de la classe.",
                      "يتلقى مترشح التجربة رمز QR فورا (حتى والبطاقة الآلية متوقفة)؛ وبعد النجوم تظهر نجوم الحصة في صفحة القسم.")},
     ]},
    {"date": "2026-11-22", "title": L("After the sessions: QR codes, certificates, “sessions done”; a reset on every reminder",
                                      "Après les séances : QR codes, certificats, « séances terminées » ; une réinitialisation sur chaque rappel",
                                      "بعد الحصص: رموز QR، الشهادات، «انتهت الحصص»؛ وإعادة ضبط في كل تذكير"),
     "items": [
         {"key": "new:qr-choice", "url": "/reminders#auto", "sends": True,
          "title": L("Choose which QR codes go after the sessions", "Choisir quels QR codes partent après les séances", "اختر رموز QR التي تُرسل بعد الحصص"),
          "steps": [L("Open Reminders: three cards are off — after each session (rate it), after the last session (the review), the certificate.",
                      "Ouvrez Rappels : trois cartes sont éteintes — après chaque séance (la noter), après la dernière séance (l'avis), le certificat.",
                      "افتح التذكيرات: ثلاث بطاقات متوقفة — بعد كل حصة (تقييمها)، بعد آخر حصة (الرأي)، الشهادة."),
                    L("Switch on the ones you want, and set when each one goes.", "Allumez celles que vous voulez, et réglez quand chacune part.",
                      "شغّل ما تريد واضبط موعد كل واحدة.")],
          "expect": L("After a session of your test class, your test candidate gets the QR code and its link; the class's page shows the session's stars.",
                      "Après une séance de votre classe de test, votre candidat de test reçoit le QR code et son lien ; la page de la classe montre les étoiles de la séance.",
                      "بعد حصة من قسم التجربة يتلقى مترشح التجربة رمز QR ورابطه؛ وتعرض صفحة القسم نجوم الحصة.")},
         {"key": "new:certificate", "url": "/reminders#auto-certificate", "sends": True,
          "title": L("The certificate, with a QR code anyone can check", "Le certificat, avec un QR code que chacun peut vérifier", "الشهادة برمز QR يمكن لأي أحد التحقق منه"),
          "steps": [L("Switch on “The certificate, with its QR code”, or press “Send the certificates” on a finished class's page.",
                      "Allumez « Le certificat, avec son QR code », ou appuyez sur « Envoyer les certificats » sur la page d'une classe terminée.",
                      "شغّل «الشهادة مع رمز QR الخاص بها»، أو اضغط «أرسل الشهادات» في صفحة قسم منته."),
                    L("Scan the QR code on the PDF with a phone.", "Scannez le QR code du PDF avec un téléphone.", "امسح رمز QR في ملف PDF بهاتف.")],
          "expect": L("Who paid in full gets the PDF; the scan opens “Certificat authentique” with the name and the program. Who still owes gets it when they pay.",
                      "Qui a tout payé reçoit le PDF ; le scan ouvre « Certificat authentique » avec le nom et la formation. Qui doit encore le reçoit quand il paie.",
                      "من دفع كاملا يتلقى ملف PDF؛ ويفتح المسح «Certificat authentique» مع الاسم والتكوين. ومن بقي عليه دين يتلقاها عند الدفع.")},
         {"key": "new:sessions-done", "url": "/reminders#auto-sessions_done", "sends": True,
          "title": L("Sessions done: complete the payment and keep going", "Séances terminées : compléter le paiement et continuer", "انتهت الحصص: أكمل الدفع وواصل"),
          "steps": [L("Have a test candidate who paid one month of a longer program; wait for their last session of that month.",
                      "Prenez un candidat de test qui a payé un mois d'une formation plus longue ; attendez sa dernière séance de ce mois.",
                      "خذ مترشح تجربة دفع شهرا من تكوين أطول؛ وانتظر آخر حصة له في ذلك الشهر.")],
          "expect": L("Some hours later (its timer): bravo, what is left to pay, the next session, the “I continue” button. Nothing if they already answered.",
                      "Quelques heures après (son minuteur) : bravo, ce qui reste à payer, la prochaine séance, le bouton « Je continue ». Rien s'il a déjà répondu.",
                      "بعد بضع ساعات (مؤقتها): تهنئة، وما بقي للدفع، والحصة القادمة، وزر «Je continue». لا شيء إذا أجاب من قبل.")},
         {"key": "new:reset", "url": "/reminders#auto", "sends": False,
          "title": L("A reset on every reminder, and one for all", "Une réinitialisation sur chaque rappel, et une pour tous", "إعادة ضبط في كل تذكير، وواحدة للجميع"),
          "steps": [L("Change a timer, then press “The original” on its card; then try “Put every reminder back as at first”.",
                      "Changez un minuteur, puis appuyez sur « L'original » sur sa carte ; puis essayez « Remettre chaque rappel comme au début ».",
                      "غيّر مؤقتا ثم اضغط «الأصل» في بطاقته؛ ثم جرّب «أرجع كل التذكيرات كما كانت في البداية».")],
          "expect": L("Words, design and timer back as at first; each reminder stays on or off as you chose.",
                      "Mots, design et minuteur reviennent comme au début ; chaque rappel reste allumé ou éteint comme vous l'avez choisi.",
                      "تعود الكلمات والتصميم والمؤقت كما كانت؛ ويبقى كل تذكير مشغلا أو متوقفا كما اخترت.")},
     ]},
    {"date": "2026-11-21", "title": L("Professors answer the technical questions, the system learns from them, you see every answer",
                                      "Les formateurs répondent aux questions techniques, le système apprend d'eux, vous voyez chaque réponse",
                                      "المكوّنون يجيبون عن الأسئلة التقنية، والنظام يتعلم منهم، وترى كل إجابة"),
     "items": [
         {"key": "new:prof-technical", "url": "/account/messages", "sends": True,
          "title": L("A technical question goes to the candidate's professor", "Une question technique va au formateur du candidat",
                     "السؤال التقني يذهب إلى مكوّن المترشح"),
          "steps": [L("From a test candidate who paid and is in a class, write “Quelle est la différence entre une liste et un tuple ?”.",
                      "Depuis un candidat de test qui a payé et est dans une classe, écrivez « Quelle est la différence entre une liste et un tuple ? ».",
                      "من مترشح تجربة دفع وهو في قسم، اكتب «Quelle est la différence entre une liste et un tuple ?»."),
                    L("Signed in as their professor, open Messages: answer, choose how it goes (as they asked, email, WhatsApp, both).",
                      "Connecté comme son formateur, ouvrez Messages : répondez, choisissez comment elle part (comme il a écrit, email, WhatsApp, les deux).",
                      "بحساب مكوّنه افتح الرسائل: أجب واختر طريقة الإرسال (كما كتب، البريد، واتساب، الاثنان).")],
          "expect": L("The candidate is told it went to the professor, then gets the answer the way chosen, signed by the professor.",
                      "Le candidat est prévenu que la question est partie au formateur, puis reçoit la réponse par le moyen choisi, signée par le formateur.",
                      "يُعلَم المترشح أن السؤال ذهب إلى المكوّن، ثم يتلقى الإجابة بالطريقة المختارة موقعة من المكوّن.")},
         {"key": "new:prof-learnt", "url": "/professors#answers", "sends": True,
          "title": L("Asked before: answered by itself with the professor's answer", "Déjà posée : répondue toute seule avec la réponse du formateur",
                     "سؤال سبق طرحه: يُجاب وحده بإجابة المكوّن"),
          "steps": [L("From another test candidate of the same program, ask the very same question.", "Depuis un autre candidat de test de la même formation, posez exactement la même question.",
                      "من مترشح تجربة آخر في نفس التكوين، اطرح السؤال نفسه تماما."),
                    L("Then from a candidate of another program.", "Puis depuis un candidat d'une autre formation.", "ثم من مترشح في تكوين آخر.")],
          "expect": L("The first gets the professor's answer at once and the professor is told; the other program's question goes to its own professor.",
                      "Le premier reçoit aussitôt la réponse du formateur et le formateur est prévenu ; la question de l'autre formation va à son propre formateur.",
                      "الأول يتلقى إجابة المكوّن فورا ويُعلَم المكوّن؛ وسؤال التكوين الآخر يذهب إلى مكوّنه.")},
         {"key": "new:prof-supervise", "url": "/professors#answers", "sends": True,
          "title": L("Every conversation with the professors, and a word to warn them", "Chaque conversation avec les formateurs, et un mot pour les prévenir",
                     "كل محادثة مع المكوّنين، وكلمة لتنبيههم"),
          "steps": [L("Open Professors › Questions & answers.", "Ouvrez Formateurs › Questions et réponses.", "افتح المكوّنون › أسئلة وأجوبة."),
                    L("On an answer, press “Warn them”, write a word, tick “Stop giving this answer by itself”, send.",
                      "Sur une réponse, appuyez sur « Le prévenir », écrivez un mot, cochez « Ne plus donner cette réponse toute seule », envoyez.",
                      "على إجابة اضغط «نبّهه»، اكتب كلمة، حدد «أوقف إعطاء هذه الإجابة وحدها»، ثم أرسل.")],
          "expect": L("The professor gets your word with the question and their answer (application, email, WhatsApp); the next candidate who asks goes to the professor again.",
                      "Le formateur reçoit votre mot avec la question et sa réponse (application, email, WhatsApp) ; le prochain candidat qui la pose va de nouveau au formateur.",
                      "يتلقى المكوّن كلمتك مع السؤال وإجابته (التطبيق، البريد، واتساب)؛ والمترشح القادم الذي يسأل يذهب إلى المكوّن من جديد.")},
         {"key": "new:ask-professor", "url": "/inbox", "sends": True,
          "title": L("From the inbox: ask their professor", "Depuis la boîte de réception : demander à son formateur", "من صندوق الوارد: اسأل مكوّنه"),
          "steps": [L("On a candidate's message waiting for your answer, press “Ask their professor”.", "Sur un message de candidat qui attend votre réponse, appuyez sur « Demander à son formateur ».",
                      "على رسالة مترشح تنتظر ردك اضغط «اسأل مكوّنه».")],
          "expect": L("It leaves your list; the professor gets it in Messages, the candidate is told; the answer is learnt like the others.",
                      "Il quitte votre liste ; le formateur le reçoit dans Messages, le candidat est prévenu ; la réponse est apprise comme les autres.",
                      "تخرج من قائمتك؛ يتلقاها المكوّن في الرسائل ويُعلَم المترشح؛ وتُحفظ الإجابة كغيرها.")},
     ]},
    {"date": "2026-11-17", "title": L("Frequent questions, FAQ posts in your design, suggestions that follow the market",
                                      "Questions fréquentes, posts FAQ dans votre style, suggestions qui suivent le marché",
                                      "الأسئلة المتكررة، منشورات الأسئلة بتصميمك، اقتراحات تتبع السوق"),
     "items": [
         {"key": "new:faq", "url": "/inbox/knowledge#faq", "sends": False,
          "title": L("The Summer Camp FAQ, answered by every assistant", "La FAQ du Summer Camp, répondue par chaque assistant",
                     "أسئلة Summer Camp، يجيب عنها كل مساعد"),
          "steps": [L("Open What the assistant knows › Frequent questions: the seven questions of your carousel are there.",
                      "Ouvrez Ce que sait l'assistant › Questions fréquentes : les sept questions de votre carrousel y sont.",
                      "افتح ما يعرفه المساعد › الأسئلة المتكررة: الأسئلة السبعة لمنشورك موجودة."),
                    L("Ask Yasmine “kifech el wa9t fel summer camp ?”, then “quels sont les horaires ?”.",
                      "Demandez à Yasmine « kifech el wa9t fel summer camp ? », puis « quels sont les horaires ? ».",
                      "اسأل ياسمين «kifech el wa9t fel summer camp ؟» ثم «ما هي المواعيد؟».")],
          "expect": L("The first gets the Summer Camp's Saturdays and Wednesdays; the second, without the Summer Camp, never does.",
                      "La première reçoit les samedis et mercredis du Summer Camp ; la seconde, sans le Summer Camp, jamais.",
                      "الأول يحصل على أيام السبت والأربعاء لـSummer Camp؛ والثاني، دون ذكره، لا يحصل عليها أبدا.")},
         {"key": "new:faq-posts", "url": "/social#faq", "sends": False,
          "title": L("FAQ posts in your design, a theme per season", "Posts FAQ dans votre style, un thème par saison", "منشورات الأسئلة بتصميمك، لكل موسم طابعه"),
          "steps": [L("Open Social media › FAQ posts.", "Ouvrez Réseaux sociaux › Posts FAQ.", "افتح مواقع التواصل › منشورات الأسئلة."),
                    L("Change the season, then download the carousel.", "Changez la saison, puis téléchargez le carrousel.", "غيّر الموسم ثم نزّل المنشور.")],
          "expect": L("Your slides: the brick wall, the season's sticker, the orange bar, the answer on pink, your number; a last “contact us” slide and the caption.",
                      "Vos slides : le mur de briques, l'autocollant de la saison, la barre orange, la réponse sur fond rose, votre numéro ; une dernière « contact us » et le texte.",
                      "شرائحك: جدار الطوب، ملصق الموسم، الشريط البرتقالي، الإجابة على الوردي، رقمك؛ شريحة أخيرة «contact us» والنص.")},
         {"key": "new:faq-read", "url": "/inbox/knowledge#faq", "sends": False,
          "title": L("A carousel's pictures read by themselves", "Les images d'un carrousel lues toutes seules", "صور المنشور تُقرأ وحدها"),
          "steps": [L("In Frequent questions, press “Read a carousel's pictures” and choose the slides of a post.",
                      "Dans Questions fréquentes, appuyez sur « Lire les images d'un carrousel » et choisissez les slides d'un post.",
                      "في الأسئلة المتكررة اضغط «اقرأ صور منشور» واختر شرائح منشور.")],
          "expect": L("Each slide's question and answer, ready to check and keep.", "La question et la réponse de chaque slide, prêtes à vérifier et garder.",
                      "سؤال وإجابة كل شريحة، جاهزان للتحقق والحفظ.")},
         {"key": "new:market-ideas", "url": "/system/control#ideas", "sends": False,
          "title": L("Suggestions that follow the market", "Des suggestions qui suivent le marché", "اقتراحات تتبع السوق"),
          "steps": [L("Open Control room › Suggestions and press “Read the market again now”.", "Ouvrez Salle de contrôle › Suggestions et appuyez sur « Relire le marché maintenant ».",
                      "افتح غرفة المراقبة › الاقتراحات واضغط «أعد قراءة السوق الآن».")],
          "expect": L("A minute later, the ranking with the articles of training news that support each idea.",
                      "Une minute plus tard, le classement avec les articles de la formation qui soutiennent chaque idée.",
                      "بعد دقيقة، الترتيب مع مقالات أخبار التكوين التي تدعم كل فكرة.")},
     ]},
    {"date": "2026-11-16", "title": L("Control room, and answers that go by themselves", "Salle de contrôle, et réponses qui partent toutes seules",
                                      "غرفة المراقبة، وردود تُرسل وحدها"),
     "items": [
         {"key": "new:control-room", "url": "/system/control", "sends": False,
          "title": L("The live map of the application", "La carte vivante de l'application", "الخريطة الحية للتطبيق"),
          "steps": [L("Open System › Control room.", "Ouvrez Système › Salle de contrôle.", "افتح النظام › غرفة المراقبة."),
                    L("Leave it open and record a payment or answer an email in another tab.",
                      "Laissez-la ouverte et enregistrez un paiement ou répondez à un email dans un autre onglet.",
                      "اتركها مفتوحة وسجّل دفعة أو أجب عن بريد في لسان آخر.")],
          "expect": L("Light runs along the lines between the parts that worked; their figures change by themselves.",
                      "La lumière court sur les lignes entre les parties qui ont travaillé ; leurs chiffres changent tout seuls.",
                      "يجري الضوء على الخطوط بين الأجزاء التي عملت؛ وتتغير أرقامها وحدها.")},
         {"key": "new:reword-send", "url": "/inbox", "sends": True,
          "title": L("Reword and send, with no other click", "Reformuler et envoyer, sans autre clic", "إعادة الصياغة والإرسال دون نقرة أخرى"),
          "steps": [L("Open a discussion with your test candidate in the Inbox.", "Ouvrez une discussion avec votre candidat de test dans la boîte de réception.",
                      "افتح محادثة مع مترشح التجربة في صندوق الوارد."),
                    L("Turn on “Send by itself when well reworded”, write “ey samedi 9h” and press “Reword and send”.",
                      "Activez « Envoyer tout seul si bien reformulé », écrivez « ey samedi 9h » et appuyez sur « Reformuler et envoyer ».",
                      "فعّل «يُرسل وحده إذا أُحسنت الصياغة»، اكتب «ey samedi 9h» واضغط «إعادة الصياغة والإرسال»."),
                    L("Try again and press “Stop” during the 3 seconds.", "Recommencez et appuyez sur « Arrêter » pendant les 3 secondes.",
                      "أعد المحاولة واضغط «إيقاف» خلال الثواني الثلاث.")],
          "expect": L("A green bar for 3 seconds, then “Answer sent”. With Stop, nothing goes. A changed figure or an added name waits, with the reason in red.",
                      "Une barre verte pendant 3 secondes, puis « Réponse envoyée ». Avec Arrêter, rien ne part. Un chiffre changé ou un nom ajouté attend, avec la raison en rouge.",
                      "شريط أخضر لثلاث ثوان، ثم «تم إرسال الرد». مع الإيقاف لا يُرسل شيء. الرقم المتغير أو الاسم المضاف ينتظر مع السبب بالأحمر.")},
     ]},
    {"date": "2026-11-15", "title": L("Before you answer, Reword everywhere, Yasmine writes", "Avant de répondre, Reformuler partout, Yasmine écrit",
                                      "قبل أن تجيب، إعادة الصياغة في كل مكان، ياسمين تكتب"),
     "items": [
         {"key": "new:about-say", "url": "/inbox", "sends": False,
          "title": L("About the candidate, or what to say", "Le candidat, ou quoi lui dire", "عن المترشح، أو ماذا تقول له"),
          "steps": [L("Open any discussion in the Inbox.", "Ouvrez n'importe quelle discussion dans la boîte de réception.", "افتح أي محادثة في صندوق الوارد."),
                    L("Switch between “About” and “What to say”; tap one sentence.", "Passez de « À propos de » à « Quoi lui dire » ; touchez une phrase.",
                      "بدّل بين «حول» و«ماذا تقول له»؛ انقر على جملة.")],
          "expect": L("Their programs, payments, class, presence and feelings; the sentence goes into your answer.",
                      "Ses formations, paiements, classe, présence et ressentis ; la phrase va dans votre réponse.",
                      "برامجه ودفعاته وقسمه وحضوره ومشاعره؛ وتُضاف الجملة إلى ردك.")},
         {"key": "new:reword-bar", "url": "/inbox/compose", "sends": False,
          "title": L("Reword under every message box", "Reformuler sous chaque case de message", "إعادة الصياغة تحت كل خانة رسالة"),
          "steps": [L("In Compose, Team chat or Reminders, write “ija ghodwa m3a 9h”.", "Dans Écrire, la discussion d'équipe ou les rappels, écrivez « ija ghodwa m3a 9h ».",
                      "في كتابة رسالة أو محادثة الفريق أو التذكيرات، اكتب «ija ghodwa m3a 9h»."),
                    L("Press “Reword”, then “Put my words back”.", "Appuyez sur « Reformuler », puis « Remettre mes mots ».", "اضغط «إعادة الصياغة» ثم «أرجع كلماتي».")],
          "expect": L("A proper message in French, 9h kept; your words come back with one tap. Nothing is sent.",
                      "Un vrai message en français, 9h gardé ; vos mots reviennent d'un appui. Rien n'est envoyé.",
                      "رسالة سليمة بالفرنسية مع الإبقاء على 9h؛ وتعود كلماتك بنقرة. لا يُرسل شيء.")},
         {"key": "new:yasmine-write", "url": "/", "sends": True,
          "title": L("Yasmine writes: “write to … winik”", "Yasmine écrit : « écris à … winik »", "ياسمين تكتب: «اكتب لـ… وينك»"),
          "steps": [L("Open Yasmine and write “write to <your test candidate's first name> winik”.",
                      "Ouvrez Yasmine et écrivez « écris à <prénom de votre candidat de test> winik ».",
                      "افتح ياسمين واكتب «اكتب لـ<اسم مترشح التجربة> وينك»."),
                    L("Try with a first name several people have, then the same order again.",
                      "Essayez avec un prénom que plusieurs personnes ont, puis la même demande encore.",
                      "جرّب باسم يحمله عدة أشخاص، ثم الطلب نفسه مرة أخرى.")],
          "expect": L("She says “winik = où es-tu”, rewords and sends. Several people: one tap each; the second time she takes the one you chose and says so.",
                      "Elle dit « winik = où es-tu », reformule et envoie. Plusieurs personnes : un appui chacune ; la deuxième fois elle prend celle choisie et le dit.",
                      "تقول «winik = où es-tu»، تعيد الصياغة وترسل. عدة أشخاص: نقرة لكل واحد؛ وفي المرة الثانية تختار من اخترته وتقول ذلك.")},
     ]},
    {"date": "2026-11-15", "title": L("A class never runs empty", "Une classe ne tourne jamais vide", "لا يعمل قسم فارغا أبدا"),
     "items": [
         {"key": "new:empty-class", "url": "/classes/", "sends": True,
          "title": L("An emptied class removes itself", "Une classe vidée se supprime d'elle-même", "القسم الذي أُفرغ يُحذف تلقائيا"),
          "steps": [L("Make a test class that has not started, with only your test candidate in it.",
                      "Créez une classe de test pas encore commencée, avec seulement votre candidat de test.",
                      "أنشئ قسم تجربة لم يبدأ بعد، فيه مترشح التجربة فقط."),
                    L("Move your test candidate to another class, then wait 30 minutes.", "Déplacez votre candidat de test vers une autre classe, puis attendez 30 minutes.",
                      "انقل مترشح التجربة إلى قسم آخر، ثم انتظر 30 دقيقة.")],
          "expect": L("The class page first says why and when; then the class is gone, a notification gives the reason, its professor is told.",
                      "La page de la classe dit d'abord pourquoi et quand ; puis la classe disparaît, une notification donne la raison, son professeur est prévenu.",
                      "تقول صفحة القسم أولا السبب والموعد؛ ثم يختفي القسم، ويذكر إشعار السبب، ويُعلَم أستاذه.")},
     ]},
    {"date": "2026-11-15", "title": L("Reminder timers and kinds", "Minuteurs et types de rappels", "مؤقتات التذكيرات وأنواعها"),
     "items": [
         {"key": "new:reminder-timer", "url": "/reminders", "sends": True,
          "title": L("A reminder in 2 minutes", "Un rappel dans 2 minutes", "تذكير بعد دقيقتين"),
          "steps": [L("In Reminders, write one to your test candidate and choose “In” 2 minutes.", "Dans Rappels, écrivez-en un à votre candidat de test et choisissez « Dans » 2 minutes.",
                      "في التذكيرات، اكتب واحدا لمترشح التجربة واختر «بعد» دقيقتين."),
                    L("Tap a suggested kind with the automatic icon.", "Touchez un type suggéré avec l'icône automatique.", "انقر على نوع مقترح عليه رمز التلقائي.")],
          "expect": L("It goes 2 minutes later; the kind fills the form, or is set up on the automatic board in one click.",
                      "Il part 2 minutes plus tard ; le type remplit le formulaire, ou se met sur le tableau automatique en un clic.",
                      "يُرسل بعد دقيقتين؛ والنوع يملأ الاستمارة أو يُضاف إلى اللوحة التلقائية بنقرة.")},
     ]},
    {"date": "2026-11-14", "title": L("Professors, absences, monthly prices", "Professeurs, absences, prix au mois", "الأساتذة والغيابات والأسعار الشهرية"),
     "items": [
         {"key": "new:absence", "url": "/professors", "sends": True,
          "title": L("A professor asks to be absent", "Un professeur demande une absence", "أستاذ يطلب غيابا"),
          "steps": [L("As a professor (Settings › Team, “See as”), ask an absence for a few days.", "En professeur (Réglages › Équipe, « Voir comme »), demandez une absence de quelques jours.",
                      "كأستاذ (الإعدادات › الفريق، «عرض كـ»)، اطلب غيابا لبضعة أيام."),
                    L("On Professors, accept or refuse it.", "Dans Professeurs, acceptez-la ou refusez-la.", "في الأساتذة، اقبله أو ارفضه.")],
          "expect": L("Accepted: each session gets a replacement or your choice. Refused: the professor answers with one click.",
                      "Acceptée : chaque séance a un remplaçant ou votre choix. Refusée : le professeur répond d'un clic.",
                      "عند القبول: لكل حصة بديل أو اختيارك. عند الرفض: يجيب الأستاذ بنقرة.")},
     ]},
]


# ------------------------------------------------------------------
# Every page: how to test it (the page's own explanation comes from guides.py)
# ------------------------------------------------------------------

PAGES = {
    "/": ([L("Open the dashboard.", "Ouvrez le tableau de bord.", "افتح لوحة القيادة."),
           L("Press the first thing to do, or “Not now”.", "Appuyez sur la première chose à faire, ou « Pas maintenant ».", "اضغط على أول شيء يجب فعله أو «ليس الآن».")],
          L("What waits for you, with why; it disappears once done.", "Ce qui vous attend, avec pourquoi ; cela disparaît une fois fait.", "ما ينتظرك مع السبب؛ ويختفي بعد إنجازه.")),
    "/inbox": ([L("Press “⋯” › “Try the assistant with a sample email”.", "Appuyez sur « ⋯ » › « Essayer l'assistant avec un email d'exemple ».", "اضغط «⋯» › «جرّب المساعد ببريد مثال»."),
                L("Write a question about prices, then send.", "Écrivez une question sur les prix, puis envoyez.", "اكتب سؤالا عن الأسعار ثم أرسل.")],
               L("A test discussion: answered alone when sure, or a draft for you. Nothing leaves.", "Une discussion de test : répondue seule si sûre, sinon un brouillon pour vous. Rien ne part.",
                 "محادثة تجربة: يُجاب عنها وحدها إن كان واثقا، وإلا مسودة لك. لا يخرج شيء.")),
    "/payments": ([L("Record a payment for your test candidate.", "Enregistrez un paiement pour votre candidat de test.", "سجّل دفعة لمترشح التجربة."),
                   L("Drop a receipt picture in “Payment proofs”.", "Déposez la photo d'un reçu dans « Preuves de paiement ».", "ضع صورة وصل في «إثباتات الدفع».")],
                  L("The amount left changes; once paid in full they are placed in a class. The receipt is read and checked.",
                    "Le reste à payer change ; payé en entier, il est placé dans une classe. Le reçu est lu et vérifié.",
                    "يتغير المبلغ المتبقي؛ وعند الدفع الكامل يُوضع في قسم. ويُقرأ الوصل ويُتحقق منه.")),
    "/reminders": ([L("Make a reminder for your test candidate in 2 minutes.", "Créez un rappel pour votre candidat de test dans 2 minutes.", "أنشئ تذكيرا لمترشح التجربة بعد دقيقتين."),
                    L("Switch an automatic reminder off, then on.", "Coupez un rappel automatique, puis rallumez-le.", "أوقف تذكيرا تلقائيا ثم شغّله.")],
                   L("It goes at the time; the board shows each automatic reminder with its timer.", "Il part à l'heure ; le tableau montre chaque rappel automatique avec son minuteur.",
                     "يُرسل في وقته؛ وتعرض اللوحة كل تذكير تلقائي مع مؤقته.")),
    "/candidate/all": ([L("Search your test candidate and open their file.", "Cherchez votre candidat de test et ouvrez son dossier.", "ابحث عن مترشح التجربة وافتح ملفه."),
                        L("Look at each tab: programs, learning, behaviour, emails.", "Regardez chaque onglet : formations, apprentissage, comportement, emails.",
                          "انظر في كل لسان: البرامج، التعلم، السلوك، الرسائل.")],
                       L("One card per person with the next step; the file holds everything about them.", "Une carte par personne avec la prochaine étape ; le dossier contient tout sur elle.",
                         "بطاقة لكل شخص مع الخطوة التالية؛ والملف يحوي كل شيء عنه.")),
    "/classes/": ([L("Open a class, then “Parameters”.", "Ouvrez une classe, puis « Paramètres ».", "افتح قسما ثم «الإعدادات»."),
                   L("Open its presence sheet and its course.", "Ouvrez sa feuille de présence et son cours.", "افتح ورقة حضوره ودرسه.")],
                  L("Its sessions, professor and candidates; changes are saved and the candidates told when dates move.",
                    "Ses séances, son professeur et ses candidats ; les changements sont gardés et les candidats prévenus si les dates bougent.",
                    "حصصه وأستاذه ومترشحوه؛ تُحفظ التغييرات ويُعلَم المترشحون إذا تغيرت المواعيد.")),
    "/professors": ([L("Open a professor's space.", "Ouvrez l'espace d'un professeur.", "افتح فضاء أستاذ."),
                     L("Add a speciality or an absence.", "Ajoutez une spécialité ou une absence.", "أضف تخصصا أو غيابا.")],
                    L("Their classes, absences and reviews; who teaches each program.", "Ses classes, absences et avis ; qui enseigne chaque formation.",
                      "أقسامه وغياباته وآراؤه؛ ومن يدرّس كل برنامج.")),
    "/quiz/all": ([L("Open a level check that was answered.", "Ouvrez un test de niveau répondu.", "افتح اختبار مستوى تمت الإجابة عنه."),
                   L("Look at the timing card.", "Regardez la carte du moment d'envoi.", "انظر إلى بطاقة توقيت الإرسال.")],
                  L("Each answer one by one, the level found and how they behaved.", "Chaque réponse une à une, le niveau trouvé et leur comportement.",
                    "كل إجابة على حدة، والمستوى المحدد، وسلوكه.")),
    "/programs/all": ([L("Open a program, then its PDF.", "Ouvrez une formation, puis son PDF.", "افتح برنامجا ثم ملفه PDF."),
                       L("Look at its recommendations card.", "Regardez sa carte de recommandations.", "انظر إلى بطاقة توصياته.")],
                      L("Its weeks, price and pictures; a clean PDF; what to add from the job market.", "Ses semaines, son prix et ses images ; un PDF propre ; quoi ajouter selon le marché.",
                        "أسابيعه وسعره وصوره؛ ملف PDF أنيق؛ وما يُضاف حسب سوق العمل.")),
    "/programs/expertise": ([L("Teach a fact to one program.", "Apprenez un fait à une formation.", "علّم معلومة لبرنامج."),
                             L("Ask Yasmine about it.", "Posez-en la question à Yasmine.", "اسأل ياسمين عنها.")],
                            L("Every assistant knows it at once.", "Chaque assistant le sait aussitôt.", "يعرفها كل مساعد فورا.")),
    "/programs/documents": ([L("Make “All programs in short” in French.", "Faites « Toutes les formations en bref » en français.", "أنشئ «كل البرامج باختصار» بالفرنسية.")],
                            L("A PDF of 2 or 3 pages with the welcome page.", "Un PDF de 2 ou 3 pages avec la page d'accueil.", "ملف PDF من صفحتين أو ثلاث مع صفحة الترحيب.")),
    "/programs/videos": ([L("Play one video.", "Lancez une vidéo.", "شغّل فيديو.")],
                         L("It plays inside the application.", "Elle se lit dans l'application.", "يُعرض داخل التطبيق.")),
    "/programs/market": ([L("Paste one job offer.", "Collez une offre d'emploi.", "الصق عرض عمل.")],
                         L("Its skills are counted and compared with your programs.", "Ses compétences sont comptées et comparées à vos formations.", "تُحسب مهاراته وتُقارن ببرامجك.")),
    "/inbox/compose": ([L("Write to your test candidate, with a square and a file.", "Écrivez à votre candidat de test, avec un carré et un fichier.", "اكتب لمترشح التجربة مع مربع وملف."),
                        L("Look at the preview, then send.", "Regardez l'aperçu, puis envoyez.", "انظر إلى المعاينة ثم أرسل.")],
                       L("The email arrives as previewed, with your signature.", "L'email arrive comme dans l'aperçu, avec votre signature.", "يصل البريد كما في المعاينة مع توقيعك.")),
    "/inbox/templates": ([L("Open the welcome message, change a word, then “Send me a test”.", "Ouvrez le message de bienvenue, changez un mot, puis « M'envoyer un test ».",
                            "افتح رسالة الترحيب، غيّر كلمة ثم «أرسل لي تجربة».")],
                         L("You receive it with your change; “Reset” brings back the original.", "Vous le recevez avec votre changement ; « Rétablir » remet l'original.",
                           "تصلك بتغييرك؛ و«استعادة» تعيد الأصل.")),
    "/inbox/knowledge": ([L("Write a fact, then test a question about it.", "Écrivez un fait, puis testez une question à son sujet.", "اكتب معلومة ثم اختبر سؤالا عنها.")],
                         L("The test finds it, with how sure it is.", "Le test la trouve, avec son degré de certitude.", "يجدها الاختبار مع درجة الثقة.")),
    "/inbox/team": ([L("Write to a professor in the application.", "Écrivez à un professeur dans l'application.", "اكتب لأستاذ داخل التطبيق.")],
                    L("It appears in their messages; their answer comes back here.", "Il apparaît dans ses messages ; sa réponse revient ici.", "يظهر في رسائله؛ ويعود رده إلى هنا.")),
    "/assistant/agents": ([L("Type a sentence in “Try a sentence”.", "Tapez une phrase dans « Essayer une phrase ».", "اكتب جملة في «جرّب جملة».")],
                          L("The step and the agent that would take it light up.", "L'étape et l'agent qui la prendraient s'allument.", "تضيء الخطوة والوكيل الذي سيتولاها.")),
    "/social": ([L("Make a post idea in Tounsi, then its picture.", "Faites une idée de post en tounsi, puis son image.", "أنشئ فكرة منشور بالتونسي ثم صورتها.")],
                L("A square picture ready to download.", "Une image carrée prête à télécharger.", "صورة مربعة جاهزة للتنزيل.")),
    "/website": ([L("Press “Read again now”.", "Appuyez sur « Relire maintenant ».", "اضغط «أعد القراءة الآن».")],
                 L("What changed on 9antra.tn is listed; your own words are never replaced.", "Ce qui a changé sur 9antra.tn est listé ; vos propres mots ne sont jamais remplacés.",
                   "يُعرض ما تغير في 9antra.tn؛ ولا تُستبدل كلماتك أبدا.")),
    "/journal": ([L("Open the journal and read one article.", "Ouvrez le journal et lisez un article.", "افتح الجريدة واقرأ مقالا.")],
                 L("News per field, with pictures, read every 6 hours.", "Des nouvelles par domaine, avec images, lues toutes les 6 heures.", "أخبار حسب المجال مع صور، تُقرأ كل 6 ساعات.")),
    "/settings": ([L("Change the colour or the day/night look.", "Changez la couleur ou l'apparence jour/nuit.", "غيّر اللون أو مظهر النهار/الليل.")],
                  L("Every open page, on every device, changes at once.", "Chaque page ouverte, sur chaque appareil, change aussitôt.", "تتغير كل صفحة مفتوحة على كل جهاز فورا.")),
    "/settings/team": ([L("Add a team member who may only look at Payments.", "Ajoutez un membre qui peut seulement regarder les paiements.", "أضف عضوا يمكنه فقط رؤية الدفعات."),
                        L("Use “See as” to look as them.", "Utilisez « Voir comme » pour regarder comme lui.", "استعمل «عرض كـ» لترى كما يرى.")],
                       L("They see Payments only, without buttons to change.", "Il ne voit que les paiements, sans boutons pour changer.", "لا يرى إلا الدفعات، دون أزرار تغيير.")),
    "/settings/translations": ([L("Switch the page to French, then to Arabic.", "Passez la page en français, puis en arabe.", "حوّل الصفحة إلى الفرنسية ثم العربية.")],
                               L("The pages are in that language; a correction you make is kept.", "Les pages sont dans cette langue ; une correction faite est gardée.",
                                 "تظهر الصفحات بتلك اللغة؛ ويُحفظ أي تصحيح تقوم به.")),
    "/system": ([L("Press “Start now” on one piece of work.", "Appuyez sur « Lancer maintenant » sur un travail.", "اضغط «ابدأ الآن» على عمل.")],
                L("It runs and says when it is done.", "Il tourne et dit quand c'est fait.", "يعمل ويقول متى انتهى.")),
    "/data": ([L("Open Candidates, change a phone number, then “Excel”.", "Ouvrez Candidats, changez un numéro, puis « Excel ».", "افتح المترشحين، غيّر رقم هاتف ثم «Excel».")],
              L("The change is saved and written in the edit log; the file opens in Excel.", "Le changement est gardé et noté dans le journal ; le fichier s'ouvre dans Excel.",
                "يُحفظ التغيير ويُسجل في سجل التعديلات؛ ويُفتح الملف في Excel.")),
}


# What the application does by itself: how to see it happen (the list itself is automations.py).
AUTO = {
    "welcome": L("Register your test candidate with the form: the welcome message arrives at once.", "Inscrivez votre candidat de test par le formulaire : le message de bienvenue arrive aussitôt.",
                 "سجّل مترشح التجربة بالاستمارة: تصل رسالة الترحيب فورا."),
    "payment": L("Leave your test candidate unpaid: one reminder arrives after the delay, never a second one by itself.",
                 "Laissez votre candidat de test non payé : un rappel arrive après le délai, jamais un deuxième tout seul.",
                 "اترك مترشح التجربة دون دفع: يصل تذكير واحد بعد المهلة، ولا يُرسل ثان وحده."),
    "proofs": L("Email a picture of a receipt from your test address: it appears in Payments › proofs, read.",
                "Envoyez la photo d'un reçu depuis votre adresse de test : elle apparaît dans Paiements › preuves, lue.",
                "أرسل صورة وصل من عنوان التجربة: تظهر في الدفعات › الإثباتات مقروءة."),
    "classes": L("Record a full payment: your test candidate is placed in a class, you get one notification.",
                 "Enregistrez un paiement complet : votre candidat de test est placé dans une classe, vous recevez une notification.",
                 "سجّل دفعة كاملة: يُوضع مترشح التجربة في قسم وتصلك إشعار واحد."),
    "level": L("Once paid, the level check arrives at the time set (Level checks › timing).", "Une fois payé, le test de niveau arrive au moment choisi (Tests de niveau › moment).",
               "بعد الدفع يصل اختبار المستوى في الوقت المحدد (اختبارات المستوى › التوقيت)."),
    "countdown": L("A class starting in 7, 3 or 1 days: its candidates get the countdown email that day.", "Une classe qui commence dans 7, 3 ou 1 jours : ses candidats reçoivent l'email ce jour-là.",
                   "قسم يبدأ بعد 7 أو 3 أو يوم واحد: يصل مترشحيه بريد العد التنازلي ذلك اليوم."),
    "session_reminder": L("The day before a session of your test class, the reminder arrives.", "La veille d'une séance de votre classe de test, le rappel arrive.",
                          "قبل يوم من حصة قسم التجربة يصل التذكير."),
    "links": L("An online session: within the hour before, each candidate gets their own link.", "Une séance en ligne : dans l'heure avant, chaque candidat reçoit son lien.",
               "حصة عن بعد: قبلها بساعة يصل كل مترشح رابطه الخاص."),
    "weekly": L("A class set to automatic: after its week, the questions arrive; answer them by email “1-B, 2-A”.",
                "Une classe en automatique : après sa semaine, les questions arrivent ; répondez par email « 1-B, 2-A ».",
                "قسم على الوضع التلقائي: بعد أسبوعه تصل الأسئلة؛ أجب بالبريد «1-B, 2-A»."),
    "session": L("After a session, its questions arrive at the hours set; the answers show on the presence sheet.",
                 "Après une séance, ses questions arrivent au délai choisi ; les réponses s'affichent sur la feuille de présence.",
                 "بعد الحصة تصل أسئلتها في المهلة المحددة؛ وتظهر الإجابات في ورقة الحضور."),
    "resources": L("A week without a file: its professor is reminded before it starts.", "Une semaine sans fichier : son professeur est rappelé avant qu'elle commence.",
                   "أسبوع دون ملف: يُذكَّر أستاذه قبل بدايته."),
    "questions": L("From your test address, ask a course question: it goes to the professor, the answer comes back to you.",
                   "Depuis votre adresse de test, posez une question de cours : elle va au professeur, la réponse vous revient.",
                   "من عنوان التجربة اطرح سؤالا عن الدرس: يذهب إلى الأستاذ ويعود الرد إليك."),
    "reviews": L("When your test class finishes, the review request arrives with five stars to tap.", "Quand votre classe de test finit, la demande d'avis arrive avec cinq étoiles à toucher.",
                 "عند انتهاء قسم التجربة يصل طلب الرأي مع خمس نجوم للنقر."),
    "answers": L("Email the centre from your test address: it is answered alone when sure, or waits in the Inbox.",
                 "Écrivez au centre depuis votre adresse de test : réponse seule si sûre, sinon attente dans la boîte de réception.",
                 "راسل المركز من عنوان التجربة: يُجاب وحده إن كان واثقا وإلا ينتظر في صندوق الوارد."),
    "whatsapp": L("Needs the WhatsApp Business number: then write to it from your phone.", "Il faut le numéro WhatsApp Business : ensuite écrivez-lui depuis votre téléphone.",
                  "يتطلب رقم واتساب للأعمال: ثم راسله من هاتفك."),
    "sms": L("Needs the Android phone: then send it an SMS.", "Il faut le téléphone Android : ensuite envoyez-lui un SMS.", "يتطلب هاتف أندرويد: ثم أرسل له رسالة SMS."),
    "ways": L("Remove your test candidate's email, then remind them: it goes by WhatsApp or SMS instead.",
              "Enlevez l'email de votre candidat de test, puis rappelez-le : cela part par WhatsApp ou SMS.",
              "احذف بريد مترشح التجربة ثم ذكّره: يُرسل عبر واتساب أو SMS."),
    "recommendations": L("Open a program: its recommendations card says what was read and when.", "Ouvrez une formation : sa carte de recommandations dit ce qui a été lu et quand.",
                         "افتح برنامجا: تقول بطاقة التوصيات ما قُرئ ومتى."),
    "website": L("On Website, the date of the last reading is less than 6 hours old.", "Sur Site web, la date de la dernière lecture a moins de 6 heures.",
                 "في الموقع، تاريخ آخر قراءة أقل من 6 ساعات."),
    "report": L("Put your own address in Settings › report, every 1 day: it arrives the next day.", "Mettez votre adresse dans Réglages › rapport, tous les 1 jour : il arrive le lendemain.",
                "ضع عنوانك في الإعدادات › التقرير، كل يوم: يصل في اليوم التالي."),
    "backup": L("On System › safety, the last copy is from today and “checked”.", "Dans Système › sécurité, la dernière copie est d'aujourd'hui et « vérifiée ».",
                "في النظام › الأمان، آخر نسخة من اليوم و«متحقق منها»."),
    "friend": L("The first page of the day: Yasmine says hi with what waits for you.", "La première page du jour : Yasmine dit bonjour avec ce qui vous attend.",
                "أول صفحة في اليوم: تحييك ياسمين بما ينتظرك."),
}


# ------------------------------------------------------------------
# Marks
# ------------------------------------------------------------------

def marks(db: Session) -> dict[str, dict]:
    from app.models.test_mark import TestMark

    from app.services.schedule_utils import utc_to_local

    def when(moment):
        local = utc_to_local(moment.replace(tzinfo=None)) if moment is not None else None
        return local.strftime("%d/%m/%Y %H:%M") if local is not None else ""

    return {row.key: {"status": row.status, "note": row.note or "", "by": row.by or "", "at": when(row.at)} for row in db.query(TestMark).all()}


def mark(db: Session, key: str, status: str, note: str = "", by: str = "") -> dict:
    """It works (ok), a problem (with what), or not tested again (clear)."""
    from app.models.test_mark import TestMark

    key = (key or "").strip()[:200]
    if not key or status not in ("ok", "problem", "clear"):
        raise ValueError("Unknown test or result.")
    row = db.query(TestMark).filter(TestMark.key == key).first()
    if status == "clear":
        if row is not None:
            db.delete(row)
        db.commit()
        return {"key": key, "status": None}
    if row is None:
        row = TestMark(key=key, status=status)
        db.add(row)
    row.status, row.note, row.by, row.at = status, " ".join((note or "").split())[:600] or None, by[:80], datetime.utcnow()
    db.commit()
    return {"key": key, "status": status, "note": row.note or ""}


def book(db: Session, user=None) -> dict:
    """Everything to test, in the page's language, each with its mark: news, pages, by itself, Yasmine; and the count."""
    from app.services import abilities, automations, guides

    found = marks(db)

    def test(key, title, url, steps, expect, sends=False, text=""):
        return {"key": key, "title": title, "url": url, "steps": steps, "expect": expect, "sends": sends, "text": text, "mark": found.get(key)}

    news = [{"date": item["date"], "title": say(item["title"]),
             "tests": [test(one["key"], say(one["title"]), one["url"], [say(step) for step in one["steps"]], say(one["expect"]), one["sends"])
                       for one in item["items"]]} for item in NEWS]
    pages = []
    for group in guides.everything(user):
        rows = []
        for guide in group["pages"]:
            steps, expect = PAGES.get(guide["url"], ([], None))
            if expect is None:
                continue
            rows.append(test(f"page:{guide['url']}", ui_words.t(guide["title"]), guide["url"], [say(step) for step in steps], say(expect),
                             text=ui_words.t(guide["text"])))
        if rows:
            pages.append({"title": ui_words.t(group["title"]), "tests": rows})
    if not any(row["url"] == "/professors" for group in pages for row in group["tests"]):
        steps, expect = PAGES["/professors"]
        pages[0]["tests"].append(test("page:/professors", ui_words.t("Professors"), "/professors", [say(step) for step in steps], say(expect)))
    alone = [test(f"auto:{item['key']}", ui_words.t(item["title"]), item["change"], [say(AUTO[item["key"]])], ui_words.t(item["what"]),
                  sends=item["key"] not in ("recommendations", "website", "backup", "friend"), text=ui_words.t(item["when"]))
             for item in automations.listing(db) if item["key"] in AUTO]
    lang = ui_words.language()
    yasmine = [test(f"yasmine:{card['key']}", card["title"], None, [card["ask"]], card["text"])
               for card in (abilities._card(item, lang if lang in ("en", "fr", "ar") else "en") for item in abilities.ABILITIES
                            if abilities._for(user, item[4]))]
    every = [row for item in news for row in item["tests"]] + [row for group in pages for row in group["tests"]] + alone + yasmine
    keys = {row["key"] for row in every}
    done = [row for row in every if row["mark"]]
    problems = [row for row in every if row["mark"] and row["mark"]["status"] == "problem"]
    return {"news": news, "pages": pages, "alone": alone, "yasmine": yasmine, "problems": problems,
            "progress": {"total": len(keys), "done": len(done), "ok": len(done) - len(problems), "problems": len(problems),
                         "percent": round(100 * len(done) / len(keys)) if keys else 0}}

import json
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text, Boolean, Integer, Float, JSON
from app.database import Base


class SystemSettings(Base):
    """Centralized system configuration storage"""
    __tablename__ = "system_settings"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Email Configuration
    smtp_email = Column(String, nullable=True)
    smtp_host = Column(String, default="smtp.gmail.com")
    smtp_port = Column(Integer, default=465)
    use_ai_enhancement = Column(Boolean, default=True)
    email_retry_count = Column(Integer, default=3)
    email_retry_delay = Column(Integer, default=2)  # seconds
    
    # Reminder Settings
    payment_reminder_hours = Column(Integer, default=24)
    training_reminder_days = Column(String, default="7,3,1")  # CSV format
    enable_automated_reminders = Column(Boolean, default=True)
    default_language = Column(String, default="fr")
    
    # Class Settings
    default_class_capacity = Column(Integer, default=30)
    default_class_start_days = Column(Integer, default=10)
    auto_create_class_on_payment = Column(Boolean, default=True)
    auto_assign_professor = Column(Boolean, default=True)
    # days_after_creation | min_enrollment
    class_start_mode = Column(String, default="days_after_creation")
    min_students_to_start = Column(Integer, default=5)
    min_start_notice_days = Column(Integer, default=3)
    default_session_days = Column(String, default="sat")  # CSV of mon..sun
    default_session_start_time = Column(String, default="09:00")
    default_session_end_time = Column(String, default="13:00")

    # Email assistant: how candidate emails are answered and how emails look
    # auto = answer alone when confident | review = always ask the admin | off
    email_auto_reply_mode = Column(String, default="auto")
    email_confidence_threshold = Column(Float, default=0.7)
    # An answer the admin taught: written afresh for each candidate, or sent in the admin's own words.
    email_rewrite_taught = Column(Boolean, default=True)
    # The look of a program's PDF when nothing else is asked: brochure, classic or one_page.
    program_pdf_style = Column(String, nullable=True)
    # When the public job boards were last read (UTC), whether or not they had anything new.
    market_read_at = Column(DateTime, nullable=True)
    # A second folder, on another disk, where each daily copy of the data also goes.
    backup_second_dir = Column(String, nullable=True)
    # The design: the side of the menu (left | right) and the background (animated | plain).
    ui_menu_side = Column(String, nullable=True)
    ui_background = Column(String, nullable=True)
    # Day or night: soft (the default) | colours | night | night-blue.
    ui_mode = Column(String, nullable=True)
    email_signature = Column(Text, nullable=True)
    email_footer_note = Column(Text, nullable=True)
    email_accent_color = Column(String, default="#a42c67")

    # Program Settings
    price_online = Column(Float, default=390.0)
    price_onsite = Column(Float, default=490.0)
    program_similarity_threshold = Column(Float, default=0.85)
    enable_ai_program_suggestions = Column(Boolean, default=True)
    default_program_weeks = Column(Integer, default=12)
    
    # Admin Settings
    admin_email = Column(String, nullable=True)
    platform_name = Column(String, default="9antra")
    timezone = Column(String, default="Africa/Tunis")
    # Address candidates use to reach this application (links in emails).
    public_base_url = Column(String, nullable=True)
    # Main colour of the application's design; empty = the original berry.
    ui_color = Column(String, nullable=True)
    app_name = Column(String, nullable=True)      # the name shown in the menu and on the sign-in page
    # The progress report by email (see services/report_email.py): on or off, how many days apart,
    # to which addresses (empty: the admins'), when it last went, and when its clock started.
    report_email_on = Column(Boolean, default=True)
    report_every_days = Column(Integer, default=7)
    report_recipients = Column(Text, nullable=True)
    report_sent_at = Column(DateTime, nullable=True)
    report_since = Column(DateTime, nullable=True)
    # WhatsApp: how the assistant answers there (auto | review | off), and the rules the admin gives the assistant:
    # subjects it never answers alone (one per line) and what it should know or say (given to the model).
    whatsapp_auto_reply = Column(String, nullable=True, default="auto")
    assistant_never = Column(Text, nullable=True)
    assistant_notes = Column(Text, nullable=True)
    # The team chat: may the assistant answer a professor or a team member alone, with an answer the admin taught.
    team_auto_reply = Column(Boolean, default=False)
    # When the level check goes: "before" (some days before the first session) | "paid" (as soon as they paid in full).
    level_check_when = Column(String, nullable=True, default="before")
    level_check_days_before = Column(Integer, nullable=True, default=7)
    # The centre's own numbers, written in emails and documents so candidates can call or write on WhatsApp.
    centre_phone = Column(String, nullable=True)
    centre_whatsapp = Column(String, nullable=True)
    # How messages to candidates go (auto | email | whatsapp | sms), and the next way when one does not work.
    send_way = Column(String, nullable=True, default="auto")
    send_fallback = Column(Boolean, nullable=True, default=True)
    # Hours after registering before the one automatic payment reminder; when the welcome message's clock started.
    payment_reminder_hours = Column(Integer, nullable=True, default=24)
    welcome_since = Column(DateTime, nullable=True)
    # The centre's bank account(s), one RIB per line: a payment proof must show the money went there.
    centre_ribs = Column(Text, nullable=True)
    # The admin's short answer is reworded and sent at once, without showing it first (when the rewording is safe).
    reword_and_send = Column(Boolean, nullable=True, default=False)
    # What the admin asks the assistant to send (email, WhatsApp, SMS) goes at once (True), or is only prepared.
    assistant_auto_send = Column(Boolean, nullable=True, default=True)
    # Professors reminded to add a week's resources some days before it is taught (services/resource_reminders.py).
    resource_reminder_on = Column(Boolean, nullable=True, default=True)
    resource_reminder_days = Column(Integer, nullable=True, default=2)
    resource_reminder_text = Column(Text, nullable=True)
    # The registration form given to whoever asks how to register (empty: the form 9antra uses today).
    registration_form_url = Column(String, nullable=True)
    # A candidate follows one program at a time: the next one starts in a class at least this many days after the first ends.
    next_class_gap_days = Column(Integer, nullable=True, default=10)
    # A professor away and nobody to replace them: "ask" (the admin chooses another professor, another day or a week
    # later) or "postpone" (the session goes a week later by itself, with every session after it).
    replacement_fallback = Column(String, nullable=True, default="ask")
    # A professor asks to be away: "nobody" (the admin decides only when nobody can replace them for a session; else it
    # is accepted and the replacements are asked) or "always" (the admin decides every request). services/absences.py.
    absence_decision = Column(String, nullable=True, default="nobody")
    # Professors may ask to teach a program (the admin approves each request); off: only the admin adds what they teach.
    professor_program_requests = Column(Boolean, nullable=True, default=False)
    # Professors may take an open class from their space (services/class_takes.py): now (the admin is told) |
    # approve (the admin approves each one) | off (only the admin gives the classes).
    professor_take_classes = Column(String, nullable=True, default="now")
    # What every professor sees about the candidates of their classes (a JSON list of parts; empty: the default parts).
    # One professor can have their own choice (professors.sees). services/professor_sees.py.
    professor_sees = Column(Text, nullable=True)
    # The timer of each automatic reminder, in any unit ("45s", "30min", "24h", "7d", "2w", "1mo"): services/timings.py.
    payment_reminder_after = Column(String, nullable=True)
    session_reminder_before = Column(String, nullable=True)
    session_link_before = Column(String, nullable=True)
    level_reminder_after = Column(String, nullable=True)
    resource_reminder_before = Column(String, nullable=True)
    question_remind_after = Column(String, nullable=True)
    question_admin_after = Column(String, nullable=True)
    # The timer of each automatic reminder, in any unit ("45s", "30min", "24h", "7d", "2w", "1mo"): services/timings.py.
    payment_reminder_after = Column(String, nullable=True)
    session_reminder_before = Column(String, nullable=True)
    session_link_before = Column(String, nullable=True)
    level_reminder_after = Column(String, nullable=True)
    resource_reminder_before = Column(String, nullable=True)
    question_remind_after = Column(String, nullable=True)
    question_admin_after = Column(String, nullable=True)
    # After the sessions (services/after_sessions.py): when each message goes, after the moment it follows.
    session_qr_after = Column(String, nullable=True)
    review_qr_after = Column(String, nullable=True)
    certificate_after = Column(String, nullable=True)
    sessions_done_after = Column(String, nullable=True)
    rules_applied_at = Column(DateTime, nullable=True)   # the monthly and next-month rules applied to what existed (once)
    # Prices are for one month (services/monthly.py): one reminder this many days before a month starts; a month not
    # paid this many days after it started pauses the candidate's access (links, files, questions) until they pay.
    month_remind_days = Column(Integer, nullable=True, default=5)
    month_grace_days = Column(Integer, nullable=True, default=3)
    month_pause_on = Column(Boolean, nullable=True, default=True)
    monthly_since = Column(DateTime, nullable=True)      # months that started before this are never charged by themselves
    # The secret of the iPhone's link that sends the waiting SMS from the iPhone (services/phone_sms.py).
    phone_sms_token = Column(String, nullable=True)
    # What the phones did last for the SMS (services/sms.py remember): the iPhone's shortcut asked / sent / passed one on,
    # the Android phone was heard, the test SMS; JSON. Shown in Settings › SMS.
    phone_sms_state = Column(Text, nullable=True)
    # After each session, its questions go this many hours after it ends (services/session_check.py).
    session_check_on = Column(Boolean, nullable=True, default=True)
    session_check_hours = Column(Integer, nullable=True, default=24)
    weekly_every = Column(Integer, nullable=True, default=1)            # weekly questions: every 1, 2 or 4 weeks; 0 = stopped
    weekly_way = Column(String, nullable=True, default="auto")          # auto | email (answered by replying) | link
    session_check_since = Column(DateTime, nullable=True)       # sessions that ended before this are never asked about
    prospect_answers_on = Column(Boolean, nullable=True, default=True)   # people not registered yet get the programs' facts
    centre_address = Column(String, nullable=True)              # where the centre is, said to whoever asks
    # Who the centre is on payments: a cheque is read against these names, the assistant gives them to whoever asks.
    centre_legal_name = Column(String, nullable=True)
    centre_beneficiaries = Column(Text, nullable=True)          # names a cheque may be made out to, one per line
    centre_tax_id = Column(String, nullable=True)
    centre_email = Column(String, nullable=True)
    centre_website = Column(String, nullable=True)
    # The assistant's character (services/friend.py): name, man or woman, hair, clothes, colours, glasses, voice; as JSON.
    friend_look = Column(Text, nullable=True)
    # The reminder before each session: how many hours before it goes (services/session_reminders.py).
    session_reminder_hours = Column(Integer, nullable=True, default=24)
    # Which messages are set aside without an answer, as the admin changed it by talking (services/reply_rules.py); JSON.
    reply_rules = Column(Text, nullable=True)
    # What Yasmine changed in the system when asked (services/system_actions.py), with what it was before; JSON.
    assistant_changes = Column(Text, nullable=True)
    google_review_url = Column(String, nullable=True)           # where a happy candidate leaves a review on Google
    active_days = Column(Text, nullable=True)                   # JSON: the days the team used the application (the streak)

    # Audit
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    
    def to_dict(self) -> dict:
        """Convert settings to dictionary"""
        return {
            "email_settings": {
                "smtp_email": self.smtp_email,
                "smtp_host": self.smtp_host,
                "smtp_port": self.smtp_port,
                "use_ai_enhancement": self.use_ai_enhancement,
                "retry_count": self.email_retry_count,
                "retry_delay": self.email_retry_delay,
            },
            "reminder_settings": {
                "payment_reminder_hours": self.payment_reminder_hours,
                "training_reminder_days": [int(x) for x in self.training_reminder_days.split(",")],
                "enable_automated": self.enable_automated_reminders,
                "default_language": self.default_language,
            },
            "class_settings": {
                "default_capacity": self.default_class_capacity,
                "default_start_days": self.default_class_start_days,
                "auto_create_on_payment": self.auto_create_class_on_payment,
                "auto_assign_professor": self.auto_assign_professor,
                "start_mode": self.class_start_mode,
                "min_students_to_start": self.min_students_to_start,
                "min_start_notice_days": self.min_start_notice_days,
                "default_session_days": self.default_session_days,
                "default_session_start_time": self.default_session_start_time,
                "default_session_end_time": self.default_session_end_time,
            },
            "program_settings": {
                "price_online": self.price_online,
                "price_onsite": self.price_onsite,
                "similarity_threshold": self.program_similarity_threshold,
                "enable_ai_suggestions": self.enable_ai_program_suggestions,
                "default_weeks": self.default_program_weeks,
            },
            "admin_email": self.admin_email,
            "platform_name": self.platform_name,
            "timezone": self.timezone,
        }
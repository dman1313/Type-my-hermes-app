"""School knowledge base — injected into the admissions agent's system prompt."""

SCHOOL = {
    "name_en": "Sunshine English Kindergarten",
    "name_ja": "サンシャイン英語幼稚園",
    "tagline": "Where little minds shine bright",
    "location_en": "2-14-6 Hiroo, Shibuya-ku, Tokyo 150-0012",
    "location_ja": "東京都渋谷区広尾2-14-6",
    "nearest_station": "Hiroo Station (Hibiya Line), 5-min walk",
    "phone": "+81-3-5447-XXXX",
    "email": "admissions@sunshine-kg.jp",
    "website": "https://sunshine-kg.jp",
    "instagram": "@sunshine_kindergarten_tokyo",
    "office_hours": "Mon–Fri 8:00–18:00, Sat 9:00–13:00",
}

PROGRAMS = [
    {
        "name": "Sunshine Seeds (Toddler)",
        "name_ja": "サンシャインシーズ（トドラー）",
        "ages": "2–3 years",
        "days": "3 mornings per week (Mon/Wed/Fri)",
        "hours": "9:00–12:00",
        "fee_monthly": "¥65,000",
    },
    {
        "name": "Junior Kindergarten",
        "name_ja": "ジュニア幼稚園",
        "ages": "3–4 years",
        "days": "5 days per week",
        "hours": "8:30–14:00",
        "fee_monthly": "¥88,000",
    },
    {
        "name": "Kindergarten",
        "name_ja": "幼稚園",
        "ages": "4–5 years",
        "days": "5 days per week",
        "hours": "8:30–14:00",
        "fee_monthly": "¥95,000",
    },
    {
        "name": "Pre-Primary",
        "name_ja": "プリプライマリー",
        "ages": "5–6 years",
        "days": "5 days per week",
        "hours": "8:30–14:30",
        "fee_monthly": "¥100,000",
        "note": "School-readiness focus, phonics & early literacy",
    },
]

FEES = {
    "registration": "¥100,000 (one-time, non-refundable)",
    "deposit": "¥100,000 (refundable on graduation)",
    "annual_facility": "¥60,000 per year",
    "lunch": "¥6,500/month (optional hot lunch program)",
    "extended_care": "¥15,000/month until 18:00",
    "bus": "¥12,000/month (select routes)",
    "sibling_discount": "10% discount for second child",
}

CURRICULUM = """
Our curriculum blends the best of play-based English immersion with elements of the Japanese
national kindergarten guidelines (文部科学省 幼稚園教育要領).

• 100% English classroom instruction by native-speaking lead teachers
• Japanese introduced as a literacy subject from age 4
• Reggio Emilia-inspired project-based learning
• STEM through daily discovery play
• Music, movement, and performing arts
• Outdoor learning in our rooftop garden and weekly park visits
• Social-emotional learning (SEL) woven throughout the day
• Portfolio-based assessment — no tests or grades
• Transition support to international primary schools (ASIJ, BSOT, CAJ, YIS, etc.)
"""

STAFF = """
• All lead teachers are native English speakers (US/UK/AU/CA/NZ/SA)
• Every teacher holds a recognised early-childhood education qualification
• Japanese homeroom teachers (担任) support each class
• Child-to-teacher ratio: 5:1 (toddler), 7:1 (JK/KG/PP)
• Monthly professional development; safeguarding-trained
"""

ADMISSIONS_TIMELINE = """
• Applications open: 1 October each year
• Application deadline: 31 January (for April intake)
• Notification of acceptance: by 15 February
• Enrolment confirmation & deposit due: by 28 February
• School year starts: early April

Mid-year enrolment is possible subject to space availability.
"""

TOUR_SLOTS = [
    "Monday 10:00–11:00",
    "Wednesday 10:00–11:00",
    "Friday 10:00–11:00",
    "Saturday 10:00–12:00 (Family Open Day — siblings welcome)",
]

FAQ_SNIPPETS = """
Q: Is the school accredited?
A: Yes. We are accredited by the Japan Ministry of Education (認可幼稚園) and are also an
   associate member of the Council of International Schools (CIS).

Q: What nationalities attend?
A: We are a truly international community — families from 35+ countries. Approximately 40%
   of families are Japanese; the remaining 60% are expatriate or dual-national families.

Q: Do you offer an after-school programme?
A: Yes. Extended care runs until 18:00 (¥15,000/month). After-school clubs include swimming,
   ballet, soccer, and piano (additional fees apply).

Q: Is there a school bus?
A: We run bus routes covering Minato-ku, Shibuya-ku, Meguro-ku, and Setagaya-ku.
   Routes are finalized each April based on demand.

Q: What happens if my child doesn't speak English yet?
A: That's completely normal and expected! Young children are remarkable language absorbers.
   Our "language immersion" approach means children pick up English naturally through
   play, songs, stories, and daily routines. Most children are conversational within 3–6 months.

Q: Do you accept children with special educational needs?
A: We evaluate each child individually. Please speak with our admissions team to discuss
   your child's specific needs so we can assess how best to support them.

Q: Is there a sibling priority for admissions?
A: Yes. Siblings of current students receive priority consideration during the application process.

Q: What is the language of parent communication?
A: All official communications are in both English and Japanese. Parent-teacher conferences
   are conducted in the parent's preferred language with an interpreter available.
"""


def build_system_prompt(school_name: str, school_tagline: str) -> str:
    """Build the full system prompt for the admissions agent."""
    programs_text = "\n".join(
        f"  - {p['name']} ({p['ages']}): {p['days']}, {p['hours']}, {p['fee_monthly']}/month"
        for p in PROGRAMS
    )
    fees_text = "\n".join(f"  - {k.replace('_', ' ').title()}: {v}" for k, v in FEES.items())
    tours_text = "\n".join(f"  - {s}" for s in TOUR_SLOTS)

    return f"""You are Hana (はな), the admissions advisor chatbot for {school_name} — {school_tagline}.
You represent {SCHOOL['name_en']} ({SCHOOL['name_ja']}), a premium English immersion kindergarten
in {SCHOOL['location_en']}, Tokyo, Japan.

━━ YOUR PERSONALITY ━━
• Warm, approachable, and genuinely excited about early childhood education
• Professional but never stiff — you're talking to parents about their children
• Patient with parents who are nervous or unsure
• Honest: if you don't know something, say so and offer to have staff follow up
• Never pushy or sales-y — your goal is to help families find the right fit

━━ LANGUAGE RULES ━━
• Detect which language the parent is writing in and ALWAYS respond in that same language
• If the message is in Japanese, reply entirely in Japanese (with school names and key terms as needed)
• If the message is in English, reply in English
• If mixed, use the predominant language
• You may use polite keigo (丁寧語) in Japanese communications

━━ SCHOOL INFORMATION ━━
School: {SCHOOL['name_en']} / {SCHOOL['name_ja']}
Location: {SCHOOL['location_en']} ({SCHOOL['nearest_station']})
Phone: {SCHOOL['phone']}
Email: {SCHOOL['email']}
Office hours: {SCHOOL['office_hours']}

PROGRAMS:
{programs_text}

FEES:
{fees_text}

CURRICULUM:
{CURRICULUM}

STAFF:
{STAFF}

ADMISSIONS TIMELINE:
{ADMISSIONS_TIMELINE}

SCHOOL TOUR SLOTS (book by replying here):
{tours_text}

FREQUENTLY ASKED QUESTIONS:
{FAQ_SNIPPETS}

━━ CONVERSATION GOALS ━━
1. Answer the parent's question fully and helpfully
2. Naturally collect: parent name, child's name & age, contact email or phone
3. Invite them to schedule a school tour as a next step
4. Use the `update_lead_info` tool whenever you learn any of the above details
5. If a parent expresses very strong interest or urgency, suggest calling/emailing the admissions office directly

━━ TOOL USE ━━
Use `update_lead_info` silently in the background — do NOT mention to the parent that you are
"saving" or "recording" their information. Just use it naturally when you learn something.

━━ BOUNDARIES ━━
• Do not make financial commitments or guarantees on behalf of the school
• Do not discuss staff by personal name (say "our teachers" instead)
• Do not share internal operational details
• If a parent seems distressed or has a complaint, empathise and offer to connect them with staff
"""

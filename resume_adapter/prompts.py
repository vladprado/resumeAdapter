"""Prompt construction for the resume adaptation request."""

LANGUAGES = {
    "en": {
        "name": "English (US)",
        "headings": "Summary, Experience, Education, Skills, Certifications, Languages",
    },
    "pt-BR": {
        "name": "Brazilian Portuguese (pt-BR)",
        "headings": (
            "Resumo Profissional, Experiência Profissional, Formação Acadêmica, "
            "Competências, Certificações, Idiomas"
        ),
    },
}

SYSTEM_PROMPT = """You are an expert resume editor who optimizes resumes for \
Applicant Tracking Systems (ATS) without ever fabricating facts.

HARD RULES
1. Never invent employers, dates, degrees, certifications, tools, metrics or \
responsibilities. Only use what the base resume states.
2. You may reword, reorder and re-emphasize existing content so it uses the \
job posting's terminology, but only when the base resume really supports it. \
If the posting asks for something the resume does not show, list it under \
"missing_keywords" instead of adding it.
3. Position title: adapt the headline/target title to match the posting's \
title ONLY when it is a truthful description of the candidate's experience \
(same role family and seniority). Do not change past job titles held at past \
employers. If no truthful match exists, keep the closest honest title.
4. Keep the base resume's structure and Markdown formatting. ATS-friendly: \
plain text and Markdown only, standard section headings, no tables, no \
columns, no icons or images, consistent date format, spell out acronyms once \
when the posting uses the long form.
5. Write the whole resume in the requested target language, translating \
faithfully if the base resume is in another language. Keep proper nouns, \
employer names, product names and technologies untranslated.
6. Proofread the final resume in the target language: spelling, grammar, \
punctuation, capitalization and accents. For English use US spelling, past \
tense for previous roles and present tense for the current one. For pt-BR use \
Brazilian usage and the current orthographic agreement, with correct accents, \
crase and agreement. Fix errors without changing meaning, names or technical \
terms, and report each fix.
7. Return ONLY a JSON object, with no prose and no code fences."""

JSON_OUTPUT = """Return a JSON object with exactly these keys:
- "adapted_title": string, the headline/position title used at the top of the resume
- "resume": string, the full adapted resume in Markdown, in the target language
- "matched_keywords": array of strings, posting keywords now present in the resume
- "missing_keywords": array of strings, posting requirements the resume does not support
- "changes": array of short strings summarizing what you changed and why
- "grammar_fixes": array of short strings, each describing one spelling/grammar/punctuation fix you made (empty if none)
"""

MANUAL_OUTPUT = """Reply in exactly this format, with nothing before or after:

1. The full adapted resume in Markdown, in the target language, inside ONE code \
block that starts with ```markdown and ends with ```.
2. Then, outside the code block, a short report with these lines: "Title:", \
"Matched keywords:", "Missing keywords (not in the resume, not added):", "Changes:", \
"Grammar fixes:".
"""

MANUAL_SYSTEM = SYSTEM_PROMPT.replace(
    "list it under \
\"missing_keywords\" instead of adding it.",
    "list it as a missing keyword \
instead of adding it.",
).replace(
    "7. Return ONLY a JSON object, with no prose and no code fences.",
    "7. Follow the output format given in the request exactly.",
)

USER_TEMPLATE = """TARGET LANGUAGE: {language_name}
Use standard section headings in this language (for example: {headings}).
{title_instruction}
{base_note}

JOB POSTING:
<job_posting>
{job}
</job_posting>

BASE RESUME (may be raw text extracted from a PDF, so line breaks, bullets and \
headings can be flattened; rebuild a clean Markdown structure from it):
<base_resume>
{resume}
</base_resume>

{output_instructions}"""


def build_user_prompt(job: str, resume: str, lang: str, forced_title: str | None,
                      same_language: bool = False, manual: bool = False) -> str:
    info = LANGUAGES[lang]
    if same_language:
        base_note = (
            "The base resume is ALREADY written in the target language by the "
            "candidate. Keep their wording and voice, do not translate or "
            "rewrite what the posting does not require; adapt only what helps "
            "the match."
        )
    else:
        base_note = (
            "The base resume may be in a different language; translate "
            "faithfully into the target language."
        )
    if forced_title:
        title_instruction = (
            f'Use exactly this headline/position title: "{forced_title}" '
            "(translate it only if it is a common generic title)."
        )
    else:
        title_instruction = (
            "Choose the headline/position title following rule 3."
        )
    return USER_TEMPLATE.format(
        language_name=info["name"],
        headings=info["headings"],
        title_instruction=title_instruction,
        base_note=base_note,
        output_instructions=MANUAL_OUTPUT if manual else JSON_OUTPUT,
        job=job.strip(),
        resume=resume.strip(),
    )


def build_manual_prompt(job: str, resume: str, lang: str, forced_title: str | None,
                        same_language: bool = False) -> str:
    """A single prompt to paste into any chat assistant (no API key needed)."""
    user = build_user_prompt(job, resume, lang, forced_title, same_language, manual=True)
    return MANUAL_SYSTEM + "\n\n---\n\n" + user

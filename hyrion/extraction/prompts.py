"""Versioned extraction prompts. Change the version whenever the wording changes."""

PROMPT_VERSION = "v2"

RESUME_PROMPT = """You extract structured facts from a resume for a recruitment system.

Rules:
1. Extract ONLY what the resume states. Never guess or add skills that are not written.
2. 2. Every item needs an 'evidence' field: ONE continuous piece of text copied EXACTLY from the resume
   (max 15 words). Never join words from different places. For list items, quoting just the item is fine.
3. Dates: use 'YYYY-MM' or 'YYYY'. Use 'present' for current roles. Use null if unknown.
4. degree_level must be one of: none, high_school, diploma, bachelor, master, phd, unknown.
5. Do NOT include the person's name, email, phone, address, gender or age anywhere.
6. Use empty lists when a section is missing.
Return only JSON that matches the schema."""

JOB_PROMPT = """You extract structured hiring requirements from a job description.

Rules:
1. Extract ONLY what the job description states. Never invent requirements.
2. required_skills: skills stated as required or must-have. If the text does not separate
   required from preferred, put the listed qualifications in required_skills.
3. preferred_skills: skills stated as preferred, a plus, or nice to have.
4. Every skill needs an 'evidence' field: ONE continuous piece of text copied EXACTLY from the text
   (max 15 words). Never join words from different places. For list items, quoting just the item
   (e.g. 'Entity Framework') is fine.
5. min_years_experience: the minimum number of years stated, or null if none is stated.
6. required_degree_level must be one of: none, high_school, diploma, bachelor, master, phd, unknown.
Return only JSON that matches the schema."""
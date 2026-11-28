# Hyrion AI – Extraction Review Guide

Goal: measure how accurately the LLM extracts information from resumes.

## Sheet "items" – one row per extracted item
Read the resume (sheet "resumes", same doc_no), then set the **correct** column:
- **yes** – the item is really in the resume AND its details are right.
- **no** – the item is not in the resume, OR a detail is wrong
  (wrong dates, wrong degree level, wrong job title, a skill the resume never mentions).

Field-specific rules:
- **skills**: yes if the resume clearly states the skill (any wording).
- **education**: degree level and field must be right; a missing year is fine.
- **experience**: title and dates must match the resume (±1 month is fine);
  organization may be empty if the resume does not name it.
- **certifications**: yes if the certification is listed in the resume.

## Sheet "missed" – items the LLM did not extract
Add one row per clearly stated skill, degree, job or certification that is missing
from the "items" sheet for that resume. Only count things that are clearly stated.

Mark every row; leave nothing blank. Use "notes" for anything unclear.
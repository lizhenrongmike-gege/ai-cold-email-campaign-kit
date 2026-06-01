# Apollo.io API — Lead List Reference (TiltIt)

> Auth: header `X-Api-Key: <APOLLO_API_KEY>`. Base URL: `https://api.apollo.io`.
> Build the lead list **companies first, then decision-makers**. Test mode = 5 leads (`per_page=5`).

## [1] Company Search — `POST /api/v1/mixed_companies/search`
Find TiltIt-fit companies (video editing / post-production / content / SaaS demo agencies).

```json
{
  "organization_num_employees_ranges": ["6,15", "16,50", "51,100"],
  "q_organization_keyword_tags": ["video editing", "post production", "content creation", "saas demo", "motion graphics"],
  "page": 1,
  "per_page": 5
}
```
Returns `organizations[]` with: `id`, `name`, `website_url`, `primary_domain`, `estimated_num_employees`, `industry`, `keywords`, `linkedin_url`.

## [2] People Search — `POST /api/v1/mixed_people/api_search`
> NOTE: `mixed_people/search` is **deprecated for API keys** — use `api_search`.
> `person_titles` over-filters small agencies to 0 → gate on `person_seniorities` instead.
> This endpoint does NOT return emails (and masks `name`/`email_status`); reveal via enrichment [3].

```json
{
  "organization_ids": ["<apollo_org_id>"],
  "person_seniorities": ["owner", "founder", "c_suite", "partner", "vp", "head", "director", "manager"],
  "page": 1,
  "per_page": 10
}
```
Returns `people[]` with: `id`, `first_name`, `title`, `linkedin_url`, `organization`. (`last_name` + `email_status` masked here.)

## [3] People Enrichment (reveal email) — `POST /api/v1/people/match`
Apollo masks emails in search. Enrich to reveal.

```json
{
  "id": "<apollo_person_id>",
  "reveal_personal_emails": true
}
```
Returns `person.email` + `person.email_status` (`verified` / `likely to engage` / `unavailable`).

## Notes
- Rate limits apply per plan. Back off on `429`.
- Only export `email_status == "verified"` for the test batch.
- Never log the key. It lives in `.env` as `APOLLO_API_KEY`.
- Full docs: https://docs.apollo.io/reference/introduction

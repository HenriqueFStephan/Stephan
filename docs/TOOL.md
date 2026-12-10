# HSE campaign (`/tool`)

This is the store for one company’s HSE Management Standards Indicator Tool wave: about 300 anonymous answers, plus the invitation list used to send each person a link. It replaces nothing on the public site. A public-site schema (pages, posts, comments, practice contact details) was drafted elsewhere and has been discarded. Do not rebuild it.

`/modeloq` is not this campaign. It is the UNICAMP revalidation page: that study's consent term, then its own Anexo B, then these same 35 items. It posts nothing and it does not use this database.

`/tool` shows a consent page, then the 35 items. On a campaign link the consent page names the company that owns the invitation. The sociodemographic questionnaire is not on the page. With `?t=`, that is the campaign form. Without a token, it is the local reading and posts nothing. The 35 sentences live in `frontend/src/app/features/tool/hse-it.ts` and are not copied into the database. Portuguese is the source; English is translated from it. See [Item wording](#item-wording). Older Anexo B codes can still sit on an answer; the sentences that used to ask for them live in `frontend/src/app/features/tool/profile.ts`. The database stores codes.

## Where PostgreSQL runs

The API already runs on the existing Lightsail instance in São Paulo (`docs/workflows/deploy-lightsail.md`). The campaign database is PostgreSQL on that same machine. It listens on `127.0.0.1` only. The API is the only process that connects.

A Lightsail managed database is a different product (from about $15 a month) and is out of scope. Do not create one. `scripts/postgres_on_lightsail.sh` installs packages on the instance that is already paid for. If a screen asks for a new database product or a card, stop.

Local work uses the same engine, published only to `127.0.0.1:5432`. See [Local setup](#local-setup).

## Connection string

`DATABASE_URL` lives with the other secrets:

- locally, repo-root `debt.txt` (gitignored)
- on the server, `/opt/stephan/debt.txt`, which deploy does not replace

`debt.txt.example` names the key and leaves it empty. The local Docker password `stephan` is a development default in `docker-compose.yml`. It is not the Lightsail password. The server script generates that password on the machine and writes the URL into `debt.txt` without printing it.

The API refuses a URL whose host is not `127.0.0.1`, `localhost`, `::1`, or the Compose name `db`. A managed-database hostname will not connect.

An empty `DATABASE_URL`, or any non-PostgreSQL value, leaves the rest of the site up. The company overview stays the simulated wave. The invitation list returns “database unavailable” until PostgreSQL is running.

## Companies

Two companies are seeded. A later company is another row. It does not share rounds, uploads, invitations, or answers with these two.

| Slug | Name | Account |
|---|---|---|
| `internal` | Uso interno | `admin` / `admintest` |
| `hse-it` | HSE-IT | `artigo` / `voltarassamambanhas` |

Each has an open round `rodada-1`. `internal` is for tests on this project. `hse-it` is for the paper. Do not upload a client list into either.

A company that signs up gets the same open round, `rodada-1`, with its account. The internal login can place that company's list and send its video and form. Those calls are `GET /api/v1/company/accounts`, `POST /api/v1/company/accounts/{slug}/invitations`, and `POST /api/v1/company/accounts/{slug}/invitations/send`. Another login gets `403` `not_admin`. The stored rows use the chosen company's id. A list placed from the internal login is never a charge. A company signing in as itself can skip payment only when that company is `internal`. A list placed for company A is not stored on `internal`.

`/empresa` is the header Login link. `/tool` stays out of the header and the footer.

## Rounds

Invitations belong to a company and to one open round. A company can have only one round with `closed_on` empty. Uploads in this step attach to that round. “Already invited” means the email is already in this round, not that it can never be invited again. Opening another round later is a new row with `closed_on` set on the previous one. There is no screen for that yet.

## Two tables that must not meet

```
companies
   └── company_rounds
          ├── invitation_uploads     (the file the admin sent)
          │      └── invitations     email, link token, pending|submitted
          ├── hse_drafts             unfinished form, keyed by the token hash
          └── hse_responses          anonymous answers and demographics
```

There is no foreign key from `hse_responses` to `invitations`, and none from `hse_drafts` either. The draft uses the same `link_token_hash` as the invitation, so the two can be matched while the draft exists. Submitting deletes the draft. The finished answer does not keep that hash.

The email exists so we can send the link and see who has not finished. It lives only on `invitations`. The answer row does not store:

- the email
- the link token
- the invitation id
- an IP address, or any other client address

`company_id` and `round_id` are on both sides because every answer in the wave belongs to that company and that round. They are not a person. Hundreds of rows share them.

Marking an invitation `submitted` is what blocks a second response. The future form must do that in the same transaction as the insert, without copying the invitation id onto the answer:

1. Look up the invitation by `link_token_hash` where `status = 'pending'`, and lock that row.
2. Insert `hse_responses` with a new random id.
3. Delete `hse_drafts` for that hash.
4. Set the invitation to `submitted` and set `submitted_at`.
5. If the invitation was not pending, roll the whole thing back.

`submitted_on` on the answer is a date. `submitted_at` on the invitation is a timestamp. They are not the same column copied across. With a quiet day and one submission, the day can still line up with the person who finished. That is a limit of “who has finished”, not a join key to add. Do not store a shared id to make that match easier.

The link token stays on the invitation so the same link keeps working after the message is sent. `sent_at` records that the message left. The upload response does not return tokens. `link_token_hash` is the lookup key for the later form. Neither value is written on the answer.

The original file is not kept. A rejected file is not stored at all. An address whose message did not leave stays on `invitations` with `sent_at` empty. The company page lists those addresses and can send the same link again. It does not list addresses whose message already left.

## Anexo B on a stored answer

The sociodemographic page is not shown. A new form leaves every Anexo B column null. The columns stay so an older row can still be read. They are not columns on `invitations`. There is still no foreign key from an answer to an invitation.

A blank is SQL `NULL`. A finished form does not need any of these codes.

The reading after the 35 items shows each area as four equal stripes — black, red, yellow, green — for the same cuts (below the 20th percentile, up to the 50th, up to the 80th, and at or above the 80th). It does not print the percentile sentence, and it does not offer to revise the answers or start again.

Stored values are stable codes, not the sentences on the page. A name, a job title, or any other free text cannot be written into these columns.

`demographics` is that same set of codes as a JSON object, written in the same insert as the columns. It is not an open bag. Unknown keys are refused. Keys and codes are lowercase.

| Column | On a new form | Codes |
|---|---|---|
| `age_band` | not asked | `18_24`, `25_34`, `35_44`, `45_54`, `55_64`, `65_plus` |
| `gender` | not asked | `female`, `male`, `undisclosed` |
| `education` | not asked | `fundamental_incomplete`, `fundamental_complete`, `high_school_incomplete`, `high_school`, `higher_incomplete`, `higher_complete`, `postgraduate`. The retired code `fundamental` (complete and incomplete together) is still accepted on a stored row. |
| `economic_sector` | not asked | `manufacturing`, `retail`, `services`, `health`, `education`, `it`, `construction`, `transport`, `agribusiness`, `public_admin`, `other` |
| `org_size` | not asked | `micro`, `small`, `medium`, `large`, `unknown` |
| `employment_bond` | not asked | `clt`, `public_statute`, `autonomous_pj`, `intern_apprentice`, `other` |
| `tenure_org` | not asked | `lt_1`, `y1_3`, `y4_10`, `gt_10` |
| `tenure_profession` | not asked | `lt_1`, `y1_5`, `y6_15`, `gt_15` |
| `work_shift` | not asked | `day_fixed`, `night_fixed`, `rotating`, `flexible` |
| `leadership` | not asked | `yes`, `no` |
| `region` | not asked | `north`, `northeast`, `center_west`, `southeast`, `south` |

These keys are still refused, on top of any key that is not in the table above:

`name`, `nome`, `full_name`, `email`, `e-mail`, `mail`, `job`, `job_title`, `jobtitle`, `cargo`, `funcao`, `função`, `token`, `link_token`, `ip`, `invitation_id`, `invitation`

Do not add name or job title unless that is decided later, in writing, as its own change.

## Section on an answer

At submit time the form looks up the invitation by `link_token_hash`, as before, and the same transaction copies that invitation's `section` onto the new `hse_responses` row. The section is not in the request body, the draft, or the link. It is a group label shared by many people, like `company_id`. It does not make a person traceable by itself, but it narrows the group: see the next section. `hse_drafts` has no section column, because a draft is read back through its invitation.

## Preferring not to take part

Taking part is optional, so the first page of the form (with a link, not the open practice page) has a quiet "Prefiro não participar" button. It asks once ("Ao confirmar, este link não poderá mais ser usado para responder."), then calls `POST /tool/decline` with the token and shows a closing page: "Você decidiu por não responder. Você já pode fechar esta página".

- **For the link it is like an answer.** `decline_invitation` (in `campaign_store.py`) locks the invitation, drops any unfinished draft, and sets `status = 'submitted'`, so the link is used up (`/tool/access`, `/tool/responses`, and `/tool/decline` all return `409 link_used` afterwards) and the person counts in "answered" and in the percentages.
- **The choice is counted anonymously**, in `hse_declines`: `id`, `company_id`, `round_id`, `declined_on`, and the `section` the invitation carried. It has no invitation id, address, or token, the same rule as `hse_responses`, so nothing says whether a used link was an answer or a decline. A decline is not a respondent: it is in no mean, no band, and not in `respondent_count`.
- **Where the number shows.** `declined` on each round (`GET /company/rounds`), on the overview (for the section when one is picked), and on each `sections` entry. The Excel download has it on the Rodadas and Seções sheets. The rounds table on the company page has a column for it.
- A short section can let a decline be attributed too, so the open decision on the minimum section size below covers this number as well.

## Re-identification inside one company

About 300 people is still a small workplace. Age band together with gender, sector, region, or leadership can point at one person even when the row has no name. The company page must stay an aggregate. Do not add a person list of answers, a raw export, or a single-form view. The invitation list (who has not finished) is a separate list and must not be shown beside an answer.

The same warning is already in `docs/COMPANY_PORTAL.md` for groups under five. It applies to demographics here even when the whole company is large enough to show a mean.

It applies to sections too, and more sharply: a section is chosen by the company, and a small one may be a handful of people. **Open decision: the minimum size of a section.** For now a section is not held back, in the list (`sections` on the overview) or in its readings. The smallest section in the first real list has 5 people. Agree the minimum with the client before a real wave reads by section, then apply it in `company_overview.py` where `section` filters the answers.

## The instrument

HSE Management Standards Indicator Tool, 35 items, the last six months, official order. The database columns `i01`–`i35` are items 1–35 in that order, not grouped by area. Each value is the raw mark from 1 to 5. Reverse scoring is applied when a mean is calculated, not when the row is stored. Favourable score for a reverse item is `6 - raw`.

Items 1–23 use the frequency scale: 1 never, 2 seldom, 3 sometimes, 4 often, 5 always.

Items 24–35 use the agreement scale: 1 strongly disagree, 2 disagree, 3 neutral, 4 agree, 5 strongly agree.

| Area | Items | n | Reverse |
|---|---|---|---|
| Demands | 3, 6, 9, 12, 16, 18, 20, 22 | 8 | all of them |
| Control | 2, 10, 15, 19, 25, 30 | 6 | none |
| Managerial support | 8, 23, 29, 33, 35 | 5 | none |
| Peer support | 7, 24, 27, 31 | 4 | none |
| Role | 1, 4, 11, 13, 17 | 5 | none |
| Relationships | 5, 14, 21, 34 | 4 | all of them |
| Change | 26, 28, 32 | 3 | none |

Reverse item numbers: 3, 5, 6, 9, 12, 14, 16, 18, 20, 21, 22, 34.

### Item wording

Decision, 9 November 2026. The reviewed Brazilian Portuguese is the source of the 35 items. The English on the language toggle is a translation of that Portuguese. It is not the text of the UK questionnaire.

What we had before this decision was the other way around. The English column in `hse-it.ts` was the UK Health and Safety Executive wording, and the Portuguese column was a working translation written from that English. `docs/TOOL.md` called it unconfirmed. That translation is retired. Several differences in the Brazilian review are cultural, not just linguistic, and a translation that starts from the UK sentence hides them.

The canonical sentences are the `pt` fields in `frontend/src/app/features/tool/hse-it.ts`. Do not replace an English item with the UK original when the Portuguese says something else. Do not copy the sentences into the database: answers stay raw marks from 1 to 5. Order, scales, and reverse scoring are unchanged.

The wording was taken as given. Only the surface of the form was cleaned: double spaces collapsed, the space before the period on item 27 removed, the accent restored on "difíceis" (item 3), and a final period added on items 13 and 23. The comma after "mim" in item 3 was a typing error in the source note and was removed on the same day: "exigem de mim coisas difíceis de conciliar."

Items where the Brazilian sentence must not be "corrected" back toward the UK English:

| Item | Brazilian source | English on the form | UK sentence this replaces |
|---|---|---|---|
| 1 | Sei claramente o que é esperado de mim | I clearly know what is expected of me at work | I am clear what is expected of me at work |
| 3 | diferentes grupos exigem de mim coisas difíceis de conciliar | different groups demand of me things that are hard to reconcile | Different groups at work demand things from me that are hard to combine |
| 4 | Sei como fazer para executar o meu trabalho | I know how to go about carrying out my work | I know how to go about getting my job done |
| 5 | Estou sujeito a assédio pessoal… comportamentos rudes | rude words or behaviour | unkind words or behaviour |
| 8 | Recebo retorno sobre o trabalho que eu realizo | I receive feedback on the work that I carry out | I am given supportive feedback on the work I do |
| 10 | Posso decidir sobre o meu ritmo de trabalho | I can decide on my work pace | I have a say in my own work speed |
| 11 | Estou ciente quais são os meus deveres e responsabilidades | I am aware of what my duties and responsibilities are | I am clear what my duties and responsibilities are |
| 12 | Preciso deixar de lado algumas tarefas… coisas demais | I need to set some tasks aside because I have too many things to do | I have to neglect some tasks because I have too much to do |
| 13 | Eu conheço as metas e objetivos do meu departamento | I know the goals and objectives of my department | I am clear about the goals and objectives for my department |
| 14 | atrito ou animosidade entre os colegas de trabalho | friction or animosity among work colleagues | friction or anger between colleagues |
| 18 | pressionado para trabalhar por longos períodos | pressured to work for long periods | pressured to work long hours |
| 21 | Estou sujeito a constrangimentos no trabalho | I am subject to embarrassing situations at work | I am subject to bullying at work |
| 22 | pressões de tempo absurdas | I suffer absurd time pressures | I have unrealistic time pressures |
| 23 | a ajuda do meu chefe imediato para resolver problemas | my immediate boss's help to resolve work problems | my line manager to help me out with a work problem |
| 25 | algum poder de decisão sobre a minha maneira de trabalhar | some decision-making power over the way I work | some say over the way I work |
| 27 | Sou respeitado como eu mereço pelos meus colegas | I am respected by my colleagues as I deserve | I receive the respect at work I deserve from my colleagues |
| 28 | A equipe é sempre consultada sobre mudanças | The team is always consulted about changes at work | Staff are always consulted about change at work |
| 29 | algo que me incomodou no trabalho | something that bothered me at work | something that has upset or annoyed me about work |
| 32 | sou esclarecido de como elas funcionarão na prática | I am given an explanation of how they will work in practice | I am clear how they will work out in practice |
| 33 | trabalho que pode ser emocionalmente desgastante | work that can be emotionally draining | emotionally demanding work |
| 35 | Meu chefe imediato me motiva no trabalho | My immediate boss motivates me at work | My line manager encourages me at work |

Item 21 is the clearest case. "Constrangimentos" is not rendered as "bullying". The English says embarrassing situations, which is what the Brazilian sentence says.

## Access

Each person gets one link:

`https://stephan.net.br/tool?t=<link_token>`

The host is `PUBLIC_APP_URL` (default `https://stephan.net.br`), not `FRONTEND_URL`. A local API still sends the public site.

`POST /api/v1/tool/access` with the token opens the form when the invitation is `pending`. The response includes that company's name, which is shared by the whole wave and is not a person. If that link has a draft, the response includes it and the form opens where the person left off. `POST /api/v1/tool/drafts` stores the unfinished form and leaves the invitation `pending`. The same link on another device loads that draft. `POST /api/v1/tool/responses` stores the 35 raw marks on that invitation’s company and round, deletes the draft, then marks the invitation `submitted`, in one transaction. The token is not written on the answer. A second post with the same token is refused. No token: `/tool` stays the local reading and posts nothing. `/tool` is not in the header or the footer. Do not link the local reading.

The company page does not list drafts. A saved draft still counts as not finished.

Saving the list only stores it. Each new address whose channel is ready is written and held, and nothing is sent until the company uses step “2. Envio” of the card (see "Sending the video and the form" and "The steps of step 2" below). The cell decides the channel. An email goes through SMTP. The message uses the site colors and the Stephan lockup: a short note, a button, and the same link in plain text. It does not name the person. A phone number goes through the WhatsApp Cloud API as the template `send_link_form` (Portuguese BR). The named variable `{{linkform}}` is the full link. The sender is +55 19 99591-4369. SMTP settings (`SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`) and the WhatsApp settings (`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`) live in `debt.txt`. If a file uses only a channel that is missing, nothing is stored. A mixed file still stores the channel that is ready and lists the other addresses under `not_configured` without storing them. If a send fails, the address stays, `sent_at` stays empty, and the same link is tried again. An address whose message already left does not get a second message. Steps that stay outside the repo are in [MANUAL_STEPS.md](MANUAL_STEPS.md).

## Admin upload

On `/empresa`, after login, step “1. Participantes” of the card accepts one file. The API is `POST /api/v1/company/invitations` with the company session header and a multipart field named `file`. Signed in as `admin`, the same page lists every company. “Colocar a lista” and “Enviar o vídeo e o formulário” on a row call the account routes above and write that company's round, the same way this section does for the signed-in company. `GET /api/v1/company/rounds` lists every wave for that company: label, the day it opened, the day it closed (empty while open), how many people were invited, the shares who have finished and who have not, and the day of the latest anonymous answer. It does not return emails, tokens, or answers. `GET /api/v1/company/invitations` still returns the open round only. The counts are the same as before. `unsent` is the only address list, and it holds the addresses whose message has not left. `POST /api/v1/company/invitations/retry` sends those stored links again.

### Sending the video and the form

Every person gets a short tutorial video first and the link to the questionnaire after it. The video is always sent before the form.

- **Hold.** `POST /api/v1/company/invitations` stores the list and returns `accepted` (stored). Nothing leaves. `GET /api/v1/company/invitations` shows `held` (people waiting for the button), `scheduled` (a list of `{video_at, form_at, people}`), `video_ready`, and `unsent`.
- **Send.** `POST /api/v1/company/invitations/send` with the company session header. The body is `{"mode": "now"}`, or `{"mode": "schedule", "video_at": "<ISO with offset>", "form_at": "<ISO with offset>"}`. For "together", the page sends the same instant twice. The answer is `{people, video_at, form_at, immediate}`. Errors are in `detail.code`: `bad_schedule`, `form_before_video` (422), `too_far` (more than 365 days ahead, 422), `nothing_to_send`, `no_open_round` (409), `video_not_configured`, `mail_not_configured`, `whatsapp_not_configured`, `channels_not_configured` (503). A video time in the past is moved to now.
- **Order.** The form of a person leaves only after that person's video has left, and at least 60 seconds after it. The video can go days before the form. In "now" the video goes first and the form follows about a minute later.
- **Form only (admin).** On a company row, “Enviar só o formulário agora” opens a confirmation, then calls `POST /api/v1/company/accounts/{slug}/invitations/send` with `{"mode": "form_now"}`. It works for every company, `internal` included. The held addresses get no video: `video_due_at` stays empty, the form is due now and goes right after the response, and the video file does not have to exist. The answer is `{people, video_at: null, form_at, immediate: true}`. A company's own `POST /api/v1/company/invitations/send` refuses `form_now` with 403 `admin_only`.
- **Scheduler.** In production the API checks every 60 seconds (`_send_loop` in `app/main.py`), under a Postgres advisory lock so two workers never send the same row. A row that is still unsent more than 24 hours after its time is no longer retried by the loop; “Tentar de novo” on the page sends it. A row due more than 5 minutes ago and not yet sent shows under `unsent`.
- **Video on WhatsApp.** Template `stephan_video_forca_e_luz` (Portuguese BR). The body is fixed and has no variable. The header is the video file, sent as a link. WhatsApp fetches that link, so it must be a public https `mp4` of at most 16 MB.
- **Video by email.** The same choices apply. The message has a button, "Assistir ao vídeo", to the same link.
- **The link.** `GET /api/v1/video?t=<token>` serves the file only when `t` is the token of an invitation. It supports range requests, sends `X-Robots-Tag: noindex`, and answers 404 for anything else. The file is `backend/app/assets/video/tutorial.mp4`, or the path in `TUTORIAL_VIDEO_PATH`. Without the file, the send is refused with `video_not_configured`.

### The steps of step 2

The card on `/empresa` has two steps. Step 1 is the file (title “1. Participantes”). Saving the list rolls the card to step 2 (“2. Envio”), which has three rows: the video, the form and an optional reminder. Each row has “Enviar agora”, “Programar envio” (the same button becomes “Cancelar programação” once the row is scheduled) and an arrow that opens the row's details. The old single send flow (`POST /company/invitations/send`) stays for the admin on-behalf panel and for old callers.

- **Read.** `GET /company/invitations` returns, besides the fields above, `payment` (`{status, forms, unit_cents, total_cents}`, status `none`, `pending` or `ready`) and `steps` (`total` and, for `video`, `form` and `reminder`: `waiting`, `sent`, `unplanned`, `ready`, `next_at`, `earliest`). It holds counts and times only, never an address.
- **Plan.** `POST /company/invitations/step` with `{"step": "video" | "form" | "reminder", "mode": "now" | "schedule", "at": "<ISO with offset>"}`. The answer is `{step, people, at, immediate}`. `at` is required for `schedule`.
- **Cancel.** `POST /company/invitations/step/cancel` with `{"step": ...}`. It only takes back rows whose time has not come, and a step cannot be cancelled while a later step is planned.
- **Order.** The form needs the video planned first and cannot be earlier than the video. The reminder needs the form planned and goes at least 2 days after the form (`REMINDER_GAP`), counted from when the form went or is due.
- **Payment.** Every plan call is refused with `409 payment_pending` until the payment is green: the charge is `skipped` (internal) or `paid`. Nothing in the app marks a charge `paid` yet, because the payment itself is not built. The payment window on the page only shows the amount and the methods. A charge can be marked by hand: `UPDATE form_charges SET status = 'paid' WHERE round_id = '<round>';`.
- **Errors** in `detail.code`: `payment_pending`, `nothing_to_send`, `video_first`, `form_first`, `later_step_planned` (409); `form_before_video`, `too_soon` (with `earliest`), `too_far`, `bad_schedule` (422); `video_not_configured`, `mail_not_configured`, `whatsapp_not_configured`, `channels_not_configured` (503).
- **Reminder.** An email with the subject “Stephan — lembrete do questionário”, from the same sender as the form, with the same personal link. On WhatsApp it is the template `cobra_resposta` (Portuguese BR). It goes to everyone in the round, because answers are anonymous and nobody can be told apart. Its two columns are `invitations.reminder_due_at` and `reminder_sent_at`, added by `ensure_schema` with `ADD COLUMN IF NOT EXISTS`: nullable, so existing rows are untouched.
- **Video on the page.** `GET /company/tutorial-video` (session header) streams the same file the participants get, so the page can play it. 404 `video_not_configured` without the file.

Rules for every format:

- One column. The header `email` or `contato` is optional. When the first cell is one of those words, that row is the header and is not an address. When the first cell is already an email or a phone, every row is an address. A name column is rejected. Any other column is rejected. Nothing from a rejected file is stored.
- Each cell is an email or a phone number. A value with `@` that is a valid email is sent by email. A phone number is sent on WhatsApp. A Brazilian number may omit the country code. A number from another country must start with `+` and the country code. The person uploading the file does not choose. The same list can contain both.
- Empty rows are ignored.
- The same address twice in the file, including the same phone written in different formats, is reported under `duplicates_in_file` and does not get a second link.
- An address already invited in this round is reported under `already_invited` and does not get a second link.
- Emails are matched case-insensitively and stored in the normalized form. Phones are stored as digits with the country code (`5519987654321`, or `4915116976415` when the file started with `+49`). The company page shows `+55 19 98765-4321` for a Brazilian number and `+` plus the digits for any other country. A Brazilian number without the area code is invalid. A foreign number without `+` is invalid.
- UTF-8. A CSV that is not UTF-8 is rejected.
- At most 1 MB and 5 000 data rows. The wave is about 300 people.
- Other worksheets in an Excel file are not read and are not stored.
- Sections are optional, see [Sections](#sections).

### Sections

A company may split the list into sections (sectors, stores, leadership groups). A row that is exactly `[Name]` opens a section. Every contact below it belongs to that section until the next tag.

```csv
contato
[Administrativo]
pessoa.um@example.com
+55 19 98765-4321
[Loja Centro]
pessoa.dois@example.com
+55 11 3333-4444
```

Example: [`docs/tool/invitations.sections.csv`](tool/invitations.sections.csv).

- Sections are optional. A file with no `[tag]` is one flat company list and works exactly as before. Nothing changes for it, and its invitations and answers have no section.
- The tag is the only thing in its row, still one column. The name has 1 to 60 characters. It is kept as written, with the capitalization of its first appearance. `[ADM]` and `[adm]` are the same section.
- Contacts above the first tag, in a file that has tags, belong to no section. The check reports how many.
- A tag that is not clean (`[Loja` without the closing bracket, `[]`, a name over 60 characters, a bracket inside the name) rejects the whole file with `bad_section`, and nothing is stored. The contacts under a broken tag would otherwise be filed in the wrong section without anyone noticing.
- CSV (comma or semicolon) and Excel read sections. JSON has no sections.
- The same address twice in the file, in one section or in two, keeps its first place and gets one link. The repeat is an issue (below). Nothing moves a person to the other section.
- The section is stored on the invitation. The link already knows it: the person does not choose or type anything, and `/tool` shows no section. An address that was already invited in this round keeps the section it had. A second file does not move it.

**Check when the file is placed.** `POST /company/invitations/quote` (and the same route under `/company/accounts/{slug}`) stores nothing and answers, besides the price, with:

- `sections`: `[{"name": "ADM", "contacts": 8}]`, in the order of the file. `contacts` is the number of links that section gets: valid, and not a repeat of an earlier row. Empty for a flat file.
- `outside_section`: contacts above the first tag.
- `issues`: `[{"code", "value", "sections", "count"}]`. `value` is a number, an email or a section name, and `sections` says where it is. It never holds a person's name: the file has none.

| `code` | Meaning |
|---|---|
| `duplicate` | The number or email is in the file more than once. `sections` lists where, first appearance first. |
| `invalid` | A cell that is not an email or a phone. It is ignored. |
| `already_invited` | Already in this round. It gets no second link. |
| `empty_section` | A tag with no valid contact. |
| `repeated_section` | The same tag twice, read without regard to case. The contacts are joined in one section. |
| `outside_section` | `count` contacts sit above the first tag. |

`POST /company/invitations` returns the same `sections` and `issues` for the list that was stored. The company page shows both when the file is chosen, before anything is saved, and again after saving.

The JSON shape is one object, not a list of accepted variants:

```json
{
  "invitations": [
    { "email": "pessoa.um@example.com" },
    { "email": "pessoa.dois@example.com" }
  ]
}
```

Example: [`docs/tool/invitations.json`](tool/invitations.json).

A bare array or a second root key is rejected. Each invitation has `email` or `contato`, not both, and no other key (including `name`).

CSV: comma-separated. The header cell `email` or `contato` may be omitted. A phone in that column is still WhatsApp.

```csv
email
pessoa.um@example.com
pessoa.dois@example.com
```

Example: [`docs/tool/invitations.csv`](tool/invitations.csv).

Brazilian Excel often uses a semicolon. If the first line contains `;`, the separator is a semicolon. The header cell `email` or `contato` may be omitted. A trailing semicolon on a one-column file is empty and is ignored. A second header such as `nome` is rejected.

```csv
email;
pessoa.tres@example.com;
```

Example: [`docs/tool/invitations.semicolon.csv`](tool/invitations.semicolon.csv).

Excel: the first worksheet of an `.xlsx` file. Row 1 is the header `email` or `contato`, or already the first address. Same column rule as CSV. A phone stored as a number is read as digits, not as a decimal.

Example: [`docs/tool/invitations.xlsx`](tool/invitations.xlsx).

A successful response looks like this. Tokens are not included.

```json
{
  "round_label": "rodada-1",
  "accepted": 2,
  "ignored_empty": 0,
  "duplicates_in_file": [],
  "already_invited": [],
  "invalid": [],
  "not_sent": [],
  "not_configured": [],
  "quote": {
    "charge_id": "…",
    "forms": 2,
    "unit_cents": 1000,
    "total_cents": 2000,
    "provisional": true,
    "method": null,
    "charged": false
  }
}
```

`POST /company/invitations/quote` prices the file and stores nothing. `forms` is the number of new addresses. An address already invited, a duplicate, or an invalid cell does not count. The placeholder is R$ 10 per form (`unit_cents` 1000). That amount is not the final price.

`POST /company/invitations` stores the list. It no longer asks for a payment method: saving only holds the people, and the payment is checked when something is sent (see "The steps of step 2"). `method`, when given, must be one of `pix`, `pix_automatic`, `boleto`, `credit`, `credit_installments`, `debit`, `payment_link`, or `ted`. The internal company may send `skip=1`, which marks the charge `skipped` so its own lists are released for a test. Neither call debits, and the API has no recipient account yet. `charged` stays false. `409 payment_required` is no longer returned by this route.

## Tables

`companies`

| Column | |
|---|---|
| `id` | uuid |
| `slug` | unique. `internal` and `hse-it` are seeded |
| `name` | display name, not frozen |
| `created_at` | |

`company_rounds`

| Column | |
|---|---|
| `id` | uuid |
| `company_id` | |
| `label` | unique per company, `rodada-1` today |
| `opened_on` | date |
| `closed_on` | null while the round accepts uploads |

`invitation_uploads`

| Column | |
|---|---|
| `id` | uuid |
| `company_id`, `round_id` | |
| `source_name` | file name only, not a person |
| `format` | `json`, `csv`, or `xlsx` |
| `created_at` | |

`invitations`

| Column | |
|---|---|
| `id` | uuid, not copied onto an answer |
| `company_id`, `round_id`, `upload_id` | |
| `email` | normalized, empty when the channel is WhatsApp |
| `phone` | digits with country code `55`, empty when the channel is email |
| `channel` | `email` or `whatsapp` |
| `link_token` | secret in the link that was sent |
| `link_token_hash` | unique, lookup for the later form |
| `section` | optional group label from the `[Name]` row, `null` for a flat list. The person never sends it |
| `status` | `pending` or `submitted` |
| `submitted_at` | set only when status is `submitted` |
| `sent_at` | when the message left, empty if it never did |
| `created_at` | |

Unique on `(round_id, email)`. Where `phone` is set, also unique on `(round_id, phone)`.

`hse_responses`

| Column | |
|---|---|
| `id` | new random uuid |
| `company_id`, `round_id` | the wave, not a person |
| `submitted_on` | date |
| `demographics` | the same Anexo B codes as JSON, default `{}` on older rows |
| `section` | the invitation's section, copied when the answer is saved. `null` for a flat list |
| `age_band` … `region` | Anexo B codes, null when that question was skipped |
| `i01` … `i35` | raw marks 1–5, official order |

Schema file: `backend/app/db/schema.sql`. The API applies it on the first invitation request.

`record_response` in `backend/app/services/campaign_store.py` inserts an answer with no email, token, or invitation id. `POST /api/v1/tool/responses` calls it and then marks the invitation submitted, in one transaction.

## Local setup

PostgreSQL 16 in Docker, bound to localhost, same database name and role the server script creates.

```powershell
docker compose up -d db
```

That publishes `127.0.0.1:5432` only. User `stephan`, password `stephan`, database `stephan`. This password is for the laptop. Do not copy it to Lightsail.

If Docker is not installed, the same listener can be started without a Windows service:

```powershell
python scripts/postgres_local.py
```

That uses local PostgreSQL binaries, keeps the data in `%LOCALAPPDATA%\Stephan\postgres`, and binds `127.0.0.1:5432` only.

In `debt.txt`:

```
DATABASE_URL=postgresql://stephan:stephan@127.0.0.1:5432/stephan
```

Restart the API after changing `debt.txt`. The first upload creates the tables and the seeded companies.

If the API itself runs under Compose, its URL is `postgresql://stephan:stephan@db:5432/stephan` (the Compose network, still not a public port). Host-run `uvicorn` uses `127.0.0.1`.

`docker compose up` also starts the API and the site. For day-to-day work, `docker compose up -d db` plus the usual `uvicorn` and `npm start` is enough.

Check:

```powershell
docker compose ps
```

The `db` service should be healthy, and `ss` or the Docker port list should show `127.0.0.1:5432`, not `0.0.0.0:5432`.

## Lightsail

On the instance, as root, if you need to run it by hand:

```bash
sudo bash postgres_on_lightsail.sh
```

The script is in the repo at `scripts/postgres_on_lightsail.sh`. A push to `main` runs it on the instance before the API restarts. It:

- installs PostgreSQL from the Ubuntu packages already available on the instance
- sets `listen_addresses = 'localhost'`
- stops if `pg_hba.conf` allows `0.0.0.0/0` or `::/0`
- checks that port 5432 is loopback only
- creates role and database `stephan` if needed
- writes `DATABASE_URL` into `/opt/stephan/debt.txt` when that key is missing
- restarts `stephan-api` if the unit exists

It does not open a security-group port and it does not call the Lightsail database API.

After the first invitation request, the tables exist. Confirm from the server, not from your laptop:

```bash
sudo -u postgres psql -d stephan -c "\dt"
ss -ltn 'sport = :5432'
```

## What a later step still has to do

- Render `/tool` only when `t` matches a pending invitation. No token, no page.
- Save the 35 raw marks and Anexo B in one transaction with the status change above. This is what `POST /api/v1/tool/responses` does.
- Replace `admin` / `admintest` before a real list is uploaded on the server.
- Point the company overview at `hse_responses` when a real wave should replace the simulated one. Until then, `source` stays `simulated`.

# Manual steps

Checklist of work that stays outside the code. Do these when you are ready. Leave a box unchecked until that step is done. New features append a section here.

The server does not pick up this file, the backup script, or the WhatsApp list until a push to `main` deploys. `/opt/stephan/debt.txt` is not replaced by that deploy.

## Before the first company uses the form

- [ ] Turn on Lightsail automatic snapshots for the São Paulo instance that serves `stephan.net.br`. In the Lightsail console, open that instance, then Snapshots, and enable the daily automatic snapshots (keep 7). Turning them on does not create a new database. Storage is about $0.05 per GB-month. If a screen asks you to create a database or to enter a card for a database product, stop.
- [ ] Create one manual snapshot of that same instance and keep it until the first company has uploaded a list and a backup has landed in `/var/backups/stephan`.
- [ ] Choose the mailbox that should receive contact messages and order notices. Set `CONSULTING_NOTIFY_TO` to that address in the repo-root `debt.txt`, and set the same key in `/opt/stephan/debt.txt` on the server. Then restart the API: `sudo systemctl restart stephan-api`. Contact messages include the full text. An order notice includes the reference, the company name, and the plan.
- [ ] Commit and push to `main` when you want the server to run the backup and the list changes. The deploy backs up the current database first, then updates the app. Until that push, production still has the previous invitation behavior.

## WhatsApp for the form link

The number that sends is **+55 19 99591-4369**. The company does not choose a channel. A phone number in the list is sent on WhatsApp. An email is sent by email. One file can contain both.

- [ ] In Meta Business Suite, open WhatsApp Manager and use the WhatsApp Business Platform (Cloud API). This is not WhatsApp Web and not a session of the phone app.
- [ ] Register **+55 19 99591-4369** as the business number. That SIM cannot stay logged in to the regular WhatsApp app at the same time. Meta sends a code to it by text or call.
- [ ] Copy the **Phone number ID** from the API setup. It is a long numeric id. It is not +55 19 99591-4369, and it is not the id of the Meta app or of the business account. In the app, open WhatsApp, then API Setup, and copy the id shown under the sender number.
- [ ] Create a permanent access token (a system user in Business Settings, with `whatsapp_business_messaging`). A token from the API explorer expires in about a day. Do not put this token in the Angular app.
- [ ] Create a message template and wait until Meta marks it **Approved**.
  - Name: `send_link_form`
  - Language: Portuguese (BR) — `pt_BR`
  - Category: Utility
  - Body, with a single named variable, `{{linkform}}`. The variable has text before it and text after it:

```
Stephan - Avaliação de Fatores Psicossociais de Risco
Este é o seu link para o questionário das condições de trabalho:
{{linkform}}
O link é só seu. Não o reencaminhe!
```

  - Sample value for `{{linkform}}`: `https://stephan.net.br/tool?t=exemplo`
- [ ] Create the second template and wait until Meta marks it **Approved**:
  - Name: `stephan_video_forca_e_luz`
  - Language: Portuguese (BR) — `pt_BR`
  - Category: Utility
  - Header: video, with a sample uploaded. The real video is sent by link at send time, so the sample does not have to be the final file.
  - Body: plain text with **no variables**. The code sends only the header.
- [ ] Create the reminder template and wait until Meta marks it **Approved**. It is sent by `scripts/send_reminder.py`, not from the company page:
  - Name: `cobra_resposta`
  - Language: Portuguese (BR) — `pt_BR`
  - Header (text), with a single named variable, `{{sauda}}` (the greeting: `Bom dia`, `Boa tarde`, or `Boa noite`). The variable is in the **header**, so the code sends it as a header parameter. The body and the footer are fixed text with no variable, and there is no button: the person's own link is the one already sent in the form message.

```
(header)  Olá! {{sauda}}!
(body)    Você já respondeu o questionário de riscos psicossociais? Se não, ainda dá tempo!! é só clicar no link, demora uns 10 minutos! Caso já tenha respondido, fica nosso agradecimento!
(footer)  O link é anônimo e de uso único.
```

  - Run `py -3 scripts/send_reminder.py "<contact-file>"` for a dry run (nothing is sent), then with `--only "<one number>" --send` to test on one phone, then `--send` for all. `--sauda "Boa tarde"` changes the greeting. The script does not read or change invitations, so it also reaches people who already answered, and the text thanks them. It prints the numbers Meta refused, as a file to run it on again.
- [ ] Place the tutorial video at `backend/app/assets/video/tutorial.mp4` (or set `TUTORIAL_VIDEO_PATH` on the server). It must be an `mp4`, H.264 video with AAC audio, at most **16 MB** (WhatsApp refuses larger files). Without it, the video row of step 2 on `/empresa` answers that the video is not on the server and nothing is scheduled.
- [ ] Put these two lines in the repo-root `debt.txt`, and store the same values as Actions secrets `WHATSAPP_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID`. The deploy writes those two lines into `/opt/stephan/debt.txt` and leaves every other line there:

```
WHATSAPP_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
```

- [ ] Restart the API (`sudo systemctl restart stephan-api`), or push to `main` if this code is not on the server yet.

Until those two keys are set, a file that contains only phone numbers is refused and nothing from it is stored. A file that also contains emails still sends the emails, and the phones are listed on the company page as not stored.

Until the template is approved, a phone number is kept and the same link is tried again. It shows with the other addresses whose message has not left.

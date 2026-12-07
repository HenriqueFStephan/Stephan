-- HSE campaign store for /tool. PostgreSQL on the same machine as the API.
-- The API is the only client. Do not point this at a managed database.
--
-- Anonymity: invitations hold the email and the link token.
-- hse_responses does not. There is no foreign key from an answer to an invitation,
-- and the answer has no email, token, or client address.
-- company_id and round_id are the shared wave, not a person.
-- Anexo B is columns on hse_responses, the same row as the 35 items.
-- It is not stored on the invitation. demographics holds the same closed codes.
-- hse_drafts is an unfinished form for one link. Its key is the token hash,
-- so it can be matched to the invitation while it exists. Submit deletes it.
-- The draft has no email, raw token, or invitation id. The answer does not reference it.
-- Blocked keys are identifiers we already refused, not the allowed list.

CREATE TABLE IF NOT EXISTS companies (
    id uuid PRIMARY KEY,
    slug text NOT NULL UNIQUE,
    name text NOT NULL,
    cnpj text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS company_rounds (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    label text NOT NULL,
    opened_on date NOT NULL,
    closed_on date,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (company_id, label)
);

CREATE UNIQUE INDEX IF NOT EXISTS company_rounds_one_open
    ON company_rounds (company_id)
    WHERE closed_on IS NULL;

CREATE TABLE IF NOT EXISTS invitation_uploads (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    round_id uuid NOT NULL REFERENCES company_rounds (id),
    source_name text NOT NULL,
    format text NOT NULL CHECK (format IN ('json', 'csv', 'xlsx')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS invitations (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    round_id uuid NOT NULL REFERENCES company_rounds (id),
    upload_id uuid NOT NULL REFERENCES invitation_uploads (id),
    email text,
    phone text,
    channel text NOT NULL DEFAULT 'email',
    link_token text NOT NULL,
    link_token_hash text NOT NULL UNIQUE,
    status text NOT NULL CHECK (status IN ('pending', 'submitted')),
    submitted_at timestamptz,
    sent_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (round_id, email),
    CONSTRAINT invitations_submitted_pair CHECK (
        (status = 'pending' AND submitted_at IS NULL)
        OR (status = 'submitted' AND submitted_at IS NOT NULL)
    ),
    CONSTRAINT invitations_channel_pair CHECK (
        (channel = 'email' AND email IS NOT NULL AND phone IS NULL)
        OR (channel = 'whatsapp' AND phone IS NOT NULL AND email IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS invitations_round_status
    ON invitations (round_id, status);

-- Raw marks in official item order (i01 is item 1). Not reverse-scored.
-- submitted_on is a day, not a copy of invitations.submitted_at.
CREATE TABLE IF NOT EXISTS hse_responses (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    round_id uuid NOT NULL REFERENCES company_rounds (id),
    submitted_on date NOT NULL,
    demographics jsonb NOT NULL DEFAULT '{}'::jsonb,
    age_band text,
    gender text,
    education text,
    economic_sector text,
    org_size text,
    employment_bond text,
    tenure_org text,
    tenure_profession text,
    work_shift text,
    leadership text,
    region text,
    i01 smallint NOT NULL,
    i02 smallint NOT NULL,
    i03 smallint NOT NULL,
    i04 smallint NOT NULL,
    i05 smallint NOT NULL,
    i06 smallint NOT NULL,
    i07 smallint NOT NULL,
    i08 smallint NOT NULL,
    i09 smallint NOT NULL,
    i10 smallint NOT NULL,
    i11 smallint NOT NULL,
    i12 smallint NOT NULL,
    i13 smallint NOT NULL,
    i14 smallint NOT NULL,
    i15 smallint NOT NULL,
    i16 smallint NOT NULL,
    i17 smallint NOT NULL,
    i18 smallint NOT NULL,
    i19 smallint NOT NULL,
    i20 smallint NOT NULL,
    i21 smallint NOT NULL,
    i22 smallint NOT NULL,
    i23 smallint NOT NULL,
    i24 smallint NOT NULL,
    i25 smallint NOT NULL,
    i26 smallint NOT NULL,
    i27 smallint NOT NULL,
    i28 smallint NOT NULL,
    i29 smallint NOT NULL,
    i30 smallint NOT NULL,
    i31 smallint NOT NULL,
    i32 smallint NOT NULL,
    i33 smallint NOT NULL,
    i34 smallint NOT NULL,
    i35 smallint NOT NULL,
    CONSTRAINT hse_responses_range CHECK (
        i01 BETWEEN 1 AND 5
        AND i02 BETWEEN 1 AND 5
        AND i03 BETWEEN 1 AND 5
        AND i04 BETWEEN 1 AND 5
        AND i05 BETWEEN 1 AND 5
        AND i06 BETWEEN 1 AND 5
        AND i07 BETWEEN 1 AND 5
        AND i08 BETWEEN 1 AND 5
        AND i09 BETWEEN 1 AND 5
        AND i10 BETWEEN 1 AND 5
        AND i11 BETWEEN 1 AND 5
        AND i12 BETWEEN 1 AND 5
        AND i13 BETWEEN 1 AND 5
        AND i14 BETWEEN 1 AND 5
        AND i15 BETWEEN 1 AND 5
        AND i16 BETWEEN 1 AND 5
        AND i17 BETWEEN 1 AND 5
        AND i18 BETWEEN 1 AND 5
        AND i19 BETWEEN 1 AND 5
        AND i20 BETWEEN 1 AND 5
        AND i21 BETWEEN 1 AND 5
        AND i22 BETWEEN 1 AND 5
        AND i23 BETWEEN 1 AND 5
        AND i24 BETWEEN 1 AND 5
        AND i25 BETWEEN 1 AND 5
        AND i26 BETWEEN 1 AND 5
        AND i27 BETWEEN 1 AND 5
        AND i28 BETWEEN 1 AND 5
        AND i29 BETWEEN 1 AND 5
        AND i30 BETWEEN 1 AND 5
        AND i31 BETWEEN 1 AND 5
        AND i32 BETWEEN 1 AND 5
        AND i33 BETWEEN 1 AND 5
        AND i34 BETWEEN 1 AND 5
        AND i35 BETWEEN 1 AND 5
    ),
    CONSTRAINT hse_responses_demographics_object CHECK (jsonb_typeof(demographics) = 'object'),
    CONSTRAINT hse_responses_no_direct_identifiers CHECK (
        NOT jsonb_exists_any(
            demographics,
            ARRAY[
                'name',
                'nome',
                'full_name',
                'email',
                'e-mail',
                'mail',
                'job',
                'job_title',
                'jobtitle',
                'cargo',
                'funcao',
                'função',
                'token',
                'link_token',
                'ip',
                'invitation_id',
                'invitation'
            ]
        )
    ),
    CONSTRAINT hse_responses_age_band CHECK (age_band IS NULL OR age_band IN ('18_24', '25_34', '35_44', '45_54', '55_64', '65_plus')),
    CONSTRAINT hse_responses_gender CHECK (gender IS NULL OR gender IN ('female', 'male', 'undisclosed')),
    CONSTRAINT hse_responses_education CHECK (education IS NULL OR education IN ('fundamental_incomplete', 'fundamental_complete', 'high_school_incomplete', 'high_school', 'higher_incomplete', 'higher_complete', 'postgraduate', 'fundamental')),
    CONSTRAINT hse_responses_economic_sector CHECK (economic_sector IS NULL OR economic_sector IN ('manufacturing', 'retail', 'services', 'health', 'education', 'it', 'construction', 'transport', 'agribusiness', 'public_admin', 'other')),
    CONSTRAINT hse_responses_org_size CHECK (org_size IS NULL OR org_size IN ('micro', 'small', 'medium', 'large', 'unknown')),
    CONSTRAINT hse_responses_employment_bond CHECK (employment_bond IS NULL OR employment_bond IN ('clt', 'public_statute', 'autonomous_pj', 'intern_apprentice', 'other')),
    CONSTRAINT hse_responses_tenure_org CHECK (tenure_org IS NULL OR tenure_org IN ('lt_1', 'y1_3', 'y4_10', 'gt_10')),
    CONSTRAINT hse_responses_tenure_profession CHECK (tenure_profession IS NULL OR tenure_profession IN ('lt_1', 'y1_5', 'y6_15', 'gt_15')),
    CONSTRAINT hse_responses_work_shift CHECK (work_shift IS NULL OR work_shift IN ('day_fixed', 'night_fixed', 'rotating', 'flexible')),
    CONSTRAINT hse_responses_leadership CHECK (leadership IS NULL OR leadership IN ('yes', 'no')),
    CONSTRAINT hse_responses_region CHECK (region IS NULL OR region IN ('north', 'northeast', 'center_west', 'southeast', 'south'))
);

CREATE INDEX IF NOT EXISTS hse_responses_round
    ON hse_responses (round_id, submitted_on);

-- Unfinished form for one link. Deleted when that link is submitted.
-- link_token_hash matches invitations.link_token_hash for as long as this row exists.
CREATE TABLE IF NOT EXISTS hse_drafts (
    link_token_hash text PRIMARY KEY,
    place text NOT NULL CHECK (place IN ('profile', 'ask')),
    item_index smallint NOT NULL CHECK (item_index BETWEEN 0 AND 34),
    demographics jsonb NOT NULL DEFAULT '{}'::jsonb,
    age_band text,
    gender text,
    education text,
    economic_sector text,
    org_size text,
    employment_bond text,
    tenure_org text,
    tenure_profession text,
    work_shift text,
    leadership text,
    region text,
    i01 smallint,
    i02 smallint,
    i03 smallint,
    i04 smallint,
    i05 smallint,
    i06 smallint,
    i07 smallint,
    i08 smallint,
    i09 smallint,
    i10 smallint,
    i11 smallint,
    i12 smallint,
    i13 smallint,
    i14 smallint,
    i15 smallint,
    i16 smallint,
    i17 smallint,
    i18 smallint,
    i19 smallint,
    i20 smallint,
    i21 smallint,
    i22 smallint,
    i23 smallint,
    i24 smallint,
    i25 smallint,
    i26 smallint,
    i27 smallint,
    i28 smallint,
    i29 smallint,
    i30 smallint,
    i31 smallint,
    i32 smallint,
    i33 smallint,
    i34 smallint,
    i35 smallint,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT hse_drafts_demographics_object CHECK (jsonb_typeof(demographics) = 'object'),
    CONSTRAINT hse_drafts_no_direct_identifiers CHECK (
        NOT jsonb_exists_any(
            demographics,
            ARRAY[
                'name',
                'nome',
                'full_name',
                'email',
                'e-mail',
                'mail',
                'job',
                'job_title',
                'jobtitle',
                'cargo',
                'funcao',
                'função',
                'token',
                'link_token',
                'ip',
                'invitation_id',
                'invitation'
            ]
        )
    ),
    CONSTRAINT hse_drafts_age_band CHECK (age_band IS NULL OR age_band IN ('18_24', '25_34', '35_44', '45_54', '55_64', '65_plus')),
    CONSTRAINT hse_drafts_gender CHECK (gender IS NULL OR gender IN ('female', 'male', 'undisclosed')),
    CONSTRAINT hse_drafts_education CHECK (education IS NULL OR education IN ('fundamental_incomplete', 'fundamental_complete', 'high_school_incomplete', 'high_school', 'higher_incomplete', 'higher_complete', 'postgraduate', 'fundamental')),
    CONSTRAINT hse_drafts_economic_sector CHECK (economic_sector IS NULL OR economic_sector IN ('manufacturing', 'retail', 'services', 'health', 'education', 'it', 'construction', 'transport', 'agribusiness', 'public_admin', 'other')),
    CONSTRAINT hse_drafts_org_size CHECK (org_size IS NULL OR org_size IN ('micro', 'small', 'medium', 'large', 'unknown')),
    CONSTRAINT hse_drafts_employment_bond CHECK (employment_bond IS NULL OR employment_bond IN ('clt', 'public_statute', 'autonomous_pj', 'intern_apprentice', 'other')),
    CONSTRAINT hse_drafts_tenure_org CHECK (tenure_org IS NULL OR tenure_org IN ('lt_1', 'y1_3', 'y4_10', 'gt_10')),
    CONSTRAINT hse_drafts_tenure_profession CHECK (tenure_profession IS NULL OR tenure_profession IN ('lt_1', 'y1_5', 'y6_15', 'gt_15')),
    CONSTRAINT hse_drafts_work_shift CHECK (work_shift IS NULL OR work_shift IN ('day_fixed', 'night_fixed', 'rotating', 'flexible')),
    CONSTRAINT hse_drafts_leadership CHECK (leadership IS NULL OR leadership IN ('yes', 'no')),
    CONSTRAINT hse_drafts_region CHECK (region IS NULL OR region IN ('north', 'northeast', 'center_west', 'southeast', 'south')),
    CONSTRAINT hse_drafts_marks CHECK (
        (i01 IS NULL OR i01 BETWEEN 1 AND 5)
        AND (i02 IS NULL OR i02 BETWEEN 1 AND 5)
        AND (i03 IS NULL OR i03 BETWEEN 1 AND 5)
        AND (i04 IS NULL OR i04 BETWEEN 1 AND 5)
        AND (i05 IS NULL OR i05 BETWEEN 1 AND 5)
        AND (i06 IS NULL OR i06 BETWEEN 1 AND 5)
        AND (i07 IS NULL OR i07 BETWEEN 1 AND 5)
        AND (i08 IS NULL OR i08 BETWEEN 1 AND 5)
        AND (i09 IS NULL OR i09 BETWEEN 1 AND 5)
        AND (i10 IS NULL OR i10 BETWEEN 1 AND 5)
        AND (i11 IS NULL OR i11 BETWEEN 1 AND 5)
        AND (i12 IS NULL OR i12 BETWEEN 1 AND 5)
        AND (i13 IS NULL OR i13 BETWEEN 1 AND 5)
        AND (i14 IS NULL OR i14 BETWEEN 1 AND 5)
        AND (i15 IS NULL OR i15 BETWEEN 1 AND 5)
        AND (i16 IS NULL OR i16 BETWEEN 1 AND 5)
        AND (i17 IS NULL OR i17 BETWEEN 1 AND 5)
        AND (i18 IS NULL OR i18 BETWEEN 1 AND 5)
        AND (i19 IS NULL OR i19 BETWEEN 1 AND 5)
        AND (i20 IS NULL OR i20 BETWEEN 1 AND 5)
        AND (i21 IS NULL OR i21 BETWEEN 1 AND 5)
        AND (i22 IS NULL OR i22 BETWEEN 1 AND 5)
        AND (i23 IS NULL OR i23 BETWEEN 1 AND 5)
        AND (i24 IS NULL OR i24 BETWEEN 1 AND 5)
        AND (i25 IS NULL OR i25 BETWEEN 1 AND 5)
        AND (i26 IS NULL OR i26 BETWEEN 1 AND 5)
        AND (i27 IS NULL OR i27 BETWEEN 1 AND 5)
        AND (i28 IS NULL OR i28 BETWEEN 1 AND 5)
        AND (i29 IS NULL OR i29 BETWEEN 1 AND 5)
        AND (i30 IS NULL OR i30 BETWEEN 1 AND 5)
        AND (i31 IS NULL OR i31 BETWEEN 1 AND 5)
        AND (i32 IS NULL OR i32 BETWEEN 1 AND 5)
        AND (i33 IS NULL OR i33 BETWEEN 1 AND 5)
        AND (i34 IS NULL OR i34 BETWEEN 1 AND 5)
        AND (i35 IS NULL OR i35 BETWEEN 1 AND 5)
    )
);

-- One row is one person who can sign in. A company has many rows.
-- Signup creates the first row, with role owner, and leaves confirmed_at empty
-- until the link in the confirmation email is opened. The two seeded accounts
-- are confirmed already. Further emails are more rows on the same company_id,
-- each with its own password. username is the login key: an email for a
-- registered company, a short name for the seeded accounts.
-- confirm_token_hash and reset_token_hash store a hash. The raw token stays in the email.
CREATE TABLE IF NOT EXISTS company_users (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    username text NOT NULL UNIQUE,
    email text,
    role text NOT NULL DEFAULT 'member',
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE companies ADD COLUMN IF NOT EXISTS cnpj text;

CREATE UNIQUE INDEX IF NOT EXISTS companies_cnpj
    ON companies (cnpj)
    WHERE cnpj IS NOT NULL;

ALTER TABLE company_users ADD COLUMN IF NOT EXISTS email text;

ALTER TABLE company_users ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'member';

CREATE UNIQUE INDEX IF NOT EXISTS company_users_email
    ON company_users (lower(email))
    WHERE email IS NOT NULL;

ALTER TABLE company_users ADD COLUMN IF NOT EXISTS confirmed_at timestamptz;
ALTER TABLE company_users ADD COLUMN IF NOT EXISTS confirm_token_hash text;
ALTER TABLE company_users ADD COLUMN IF NOT EXISTS confirm_expires_at timestamptz;
ALTER TABLE company_users ADD COLUMN IF NOT EXISTS reset_token_hash text;
ALTER TABLE company_users ADD COLUMN IF NOT EXISTS reset_expires_at timestamptz;

CREATE UNIQUE INDEX IF NOT EXISTS company_users_confirm_token
    ON company_users (confirm_token_hash)
    WHERE confirm_token_hash IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS company_users_reset_token
    ON company_users (reset_token_hash)
    WHERE reset_token_hash IS NOT NULL;

-- Existing local lists were stored on slug pilot. They belong to the internal account.
UPDATE companies
SET slug = 'internal', name = 'Uso interno'
WHERE slug = 'pilot';

INSERT INTO companies (id, slug, name)
VALUES ('11111111-1111-4111-8111-111111111111', 'internal', 'Uso interno')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO companies (id, slug, name)
VALUES ('33333333-3333-4333-8333-333333333333', 'hse-it', 'HSE-IT')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO company_rounds (id, company_id, label, opened_on)
SELECT '22222222-2222-4222-8222-222222222222', c.id, 'rodada-1', CURRENT_DATE
FROM companies AS c
WHERE c.slug = 'internal'
  AND NOT EXISTS (
      SELECT 1
      FROM company_rounds AS r
      WHERE r.company_id = c.id
        AND r.closed_on IS NULL
  );

INSERT INTO company_rounds (id, company_id, label, opened_on)
SELECT '44444444-4444-4444-8444-444444444444', c.id, 'rodada-1', CURRENT_DATE
FROM companies AS c
WHERE c.slug = 'hse-it'
  AND NOT EXISTS (
      SELECT 1
      FROM company_rounds AS r
      WHERE r.company_id = c.id
        AND r.closed_on IS NULL
  );

ALTER TABLE invitations ADD COLUMN IF NOT EXISTS sent_at timestamptz;
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS phone text;
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS channel text DEFAULT 'email';
UPDATE invitations SET channel = 'email' WHERE channel IS NULL;
ALTER TABLE invitations ALTER COLUMN channel SET NOT NULL;
ALTER TABLE invitations ALTER COLUMN email DROP NOT NULL;
ALTER TABLE invitations DROP CONSTRAINT IF EXISTS invitations_channel_pair;
ALTER TABLE invitations ADD CONSTRAINT invitations_channel_pair CHECK (
    (channel = 'email' AND email IS NOT NULL AND phone IS NULL)
    OR (channel = 'whatsapp' AND phone IS NOT NULL AND email IS NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS invitations_round_phone
    ON invitations (round_id, phone)
    WHERE phone IS NOT NULL;

-- A saved list is held until the company sends it. form_due_at stays empty while
-- the row is held. video_due_at is when the tutorial video goes out and
-- form_due_at is when the form link goes out. The form never leaves before its
-- video. sent_at is the form, video_sent_at is the video.
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS form_due_at timestamptz;
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS video_due_at timestamptz;
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS video_sent_at timestamptz;
UPDATE invitations SET form_due_at = sent_at WHERE form_due_at IS NULL AND sent_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS invitations_due
    ON invitations (form_due_at)
    WHERE sent_at IS NULL;

-- The optional reminder, a third step after the video and the form. reminder_due_at is when it
-- goes out and reminder_sent_at is when it left. Both start empty and stay empty on every row
-- that already exists, so nothing stored before this change is touched or read differently.
-- A row with a video time and no form time is allowed now: the video step can be planned alone.
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS reminder_due_at timestamptz;
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS reminder_sent_at timestamptz;

-- Existing databases already have hse_responses. New installs get these columns
-- from CREATE TABLE, so each ADD is skipped once the column is there.
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS age_band text CONSTRAINT hse_responses_age_band CHECK (age_band IS NULL OR age_band IN ('18_24', '25_34', '35_44', '45_54', '55_64', '65_plus'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS gender text CONSTRAINT hse_responses_gender CHECK (gender IS NULL OR gender IN ('female', 'male', 'undisclosed'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS education text CONSTRAINT hse_responses_education CHECK (education IS NULL OR education IN ('fundamental_incomplete', 'fundamental_complete', 'high_school_incomplete', 'high_school', 'higher_incomplete', 'higher_complete', 'postgraduate', 'fundamental'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS economic_sector text CONSTRAINT hse_responses_economic_sector CHECK (economic_sector IS NULL OR economic_sector IN ('manufacturing', 'retail', 'services', 'health', 'education', 'it', 'construction', 'transport', 'agribusiness', 'public_admin', 'other'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS org_size text CONSTRAINT hse_responses_org_size CHECK (org_size IS NULL OR org_size IN ('micro', 'small', 'medium', 'large', 'unknown'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS employment_bond text CONSTRAINT hse_responses_employment_bond CHECK (employment_bond IS NULL OR employment_bond IN ('clt', 'public_statute', 'autonomous_pj', 'intern_apprentice', 'other'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS tenure_org text CONSTRAINT hse_responses_tenure_org CHECK (tenure_org IS NULL OR tenure_org IN ('lt_1', 'y1_3', 'y4_10', 'gt_10'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS tenure_profession text CONSTRAINT hse_responses_tenure_profession CHECK (tenure_profession IS NULL OR tenure_profession IN ('lt_1', 'y1_5', 'y6_15', 'gt_15'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS work_shift text CONSTRAINT hse_responses_work_shift CHECK (work_shift IS NULL OR work_shift IN ('day_fixed', 'night_fixed', 'rotating', 'flexible'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS leadership text CONSTRAINT hse_responses_leadership CHECK (leadership IS NULL OR leadership IN ('yes', 'no'));
ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS region text CONSTRAINT hse_responses_region CHECK (region IS NULL OR region IN ('north', 'northeast', 'center_west', 'southeast', 'south'));

-- Existing databases keep the old education check until it is replaced.
-- `fundamental` stays allowed so a row stored before the split remains valid.
ALTER TABLE hse_responses DROP CONSTRAINT IF EXISTS hse_responses_education;
ALTER TABLE hse_responses ADD CONSTRAINT hse_responses_education CHECK (education IS NULL OR education IN ('fundamental_incomplete', 'fundamental_complete', 'high_school_incomplete', 'high_school', 'higher_incomplete', 'higher_complete', 'postgraduate', 'fundamental'));
ALTER TABLE hse_drafts DROP CONSTRAINT IF EXISTS hse_drafts_education;
ALTER TABLE hse_drafts ADD CONSTRAINT hse_drafts_education CHECK (education IS NULL OR education IN ('fundamental_incomplete', 'fundamental_complete', 'high_school_incomplete', 'high_school', 'higher_incomplete', 'higher_complete', 'postgraduate', 'fundamental'));

-- Optional section of the list. The file marks it with a `[Name]` row and the link
-- knows it from then on, so the person never picks or types it. NULL means the
-- company gave no sections, or the contact sat above the first tag.
-- The section is copied from the invitation onto the answer at submit time. It is a
-- group label shared by many people, like company_id. It is not a person.
ALTER TABLE invitations ADD COLUMN IF NOT EXISTS section text;
ALTER TABLE invitations DROP CONSTRAINT IF EXISTS invitations_section_length;
ALTER TABLE invitations ADD CONSTRAINT invitations_section_length CHECK (
    section IS NULL OR char_length(section) BETWEEN 1 AND 60
);
CREATE INDEX IF NOT EXISTS invitations_round_section
    ON invitations (round_id, section);

ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS section text;
ALTER TABLE hse_responses DROP CONSTRAINT IF EXISTS hse_responses_section_length;
ALTER TABLE hse_responses ADD CONSTRAINT hse_responses_section_length CHECK (
    section IS NULL OR char_length(section) BETWEEN 1 AND 60
);
CREATE INDEX IF NOT EXISTS hse_responses_round_section
    ON hse_responses (round_id, section);

-- One quote per uploaded list. forms is the number of new links this file
-- created. The price is provisional. method stays empty until the company picks
-- one. Nothing here is a bank account or a gateway token.
CREATE TABLE IF NOT EXISTS form_charges (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    round_id uuid NOT NULL REFERENCES company_rounds (id),
    upload_id uuid NOT NULL UNIQUE REFERENCES invitation_uploads (id),
    forms integer NOT NULL CHECK (forms >= 0),
    unit_cents integer NOT NULL CHECK (unit_cents >= 0),
    total_cents integer NOT NULL CHECK (total_cents >= 0),
    provisional boolean NOT NULL DEFAULT true,
    method text,
    status text NOT NULL DEFAULT 'quoted',
    created_at timestamptz NOT NULL DEFAULT now()
);

-- A person who chose not to take part. Anonymous, like hse_responses: no invitation id,
-- no address, no token. The link itself is marked used, and nothing says which kind of
-- use it was. section is the group label the invitation carried.
CREATE TABLE IF NOT EXISTS hse_declines (
    id uuid PRIMARY KEY,
    company_id uuid NOT NULL REFERENCES companies (id),
    round_id uuid NOT NULL REFERENCES company_rounds (id),
    declined_on date NOT NULL,
    section text CHECK (section IS NULL OR char_length(section) BETWEEN 1 AND 60)
);
CREATE INDEX IF NOT EXISTS hse_declines_round_section
    ON hse_declines (round_id, section);

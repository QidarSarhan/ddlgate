# Launch kit (generated)

Use after the repository is public. Replace `QidarSarhan/ddlgate` with the real repository first. Every number below comes from `product.json`.

## One-line tagline

Lock-risk linter for Laravel and PostgreSQL migrations

## Show HN or forum title (under 80 characters)

Show HN: DDLGate - Lock-risk linter for Laravel and PostgreSQL migrations

## X / short post (under 280 characters)

DDLGate: Lock-risk linter for Laravel and PostgreSQL migrations Open source, Apache-2.0. github.com/QidarSarhan/ddlgate

## LinkedIn post (English)

A migration that passes on your laptop can freeze a busy production table, and every request queues behind one blocked statement.

Laravel makes schema changes easy to write. The lock each change takes is invisible until the deploy goes wrong.

DDLGate: ddlgate gives your agent 1 standard-library script with 15 rules covering locks, compatibility, data risks and waiver hygiene, each with a suggested fix.

Facts: 1 standard-library script; 15 rules; 0 runtime dependencies. Apache-2.0, open source.

github.com/QidarSarhan/ddlgate

## منشور بالعربية

قد ينجح ترحيل (migration) على جهازك ثم يجمّد جدولًا كثير الاستخدام في بيئة الإنتاج، فتنتظر كل الطلبات انتهاء أمر واحد معلّق.

يسهّل Laravel كتابة تغييرات المخطط، لكن القفل الذي يكتسبه كل تغيير لا يتضح إلا عند تعثّر النشر.

يوفر ddlgate لوكيلك سكربتًا واحدًا يعتمد على المكتبة القياسية ويضم 15 قاعدة لفحص الأقفال والتوافق ومخاطر البيانات وصحة الإعفاءات، مع حل مقترح لكل قاعدة.

النشر الممل ميزة. اجعل كل ترحيل كذلك.

github.com/QidarSarhan/ddlgate

## Talking points

- **Risk found before deploy**: Index builds, NOT NULL adds and table rewrites are flagged in supported text forms during review.
- **Advice fits your versions**: Version advice is limited to Laravel index syntax, older PostgreSQL defaults and proving CHECK constraints; check output does not suggest the newer NOT NULL ... NOT VALID alternative; the rule's `explain` text mentions it.
- **Understand remaining warnings**: Nullable columns and constant defaults on modern PostgreSQL avoid column-add errors, but a warning can remain without lock_timeout. Waivers need a reason.

## Rules for posting

- Show real output from the scripts, never invented screenshots.
- Say what it does not do. The limits section of the README is part of the pitch.
- No comparison claims against other projects unless you ran the comparison and can show it.

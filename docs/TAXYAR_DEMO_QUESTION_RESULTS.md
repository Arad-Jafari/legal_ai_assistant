# TaxYar — actual presentation benchmark results

Date: 2026-12-03 (Asia/Tehran). **38/38 retrieval checks executed; the full generation benchmark is incomplete.**

Classifications: **1 PASS, 3 FAIL, 34 REVIEW**. PASS is a reviewed introductory source-bounded answer; it is not legal certification or a guarantee of future live availability. No result was promoted based only on HTTP or JSON success.

## Execution and model compatibility

Requested model: `gapgpt-deepseek-v4.1-flash`. Actual served identity: `deepseek-ai/DeepSeek-V4.1-Flash`. The exact directional alias is now accepted case-insensitively; unrelated and missing returned identities are rejected. Requested/returned identities remain separate in usage diagnostics. Qwen support remains.

The local `.env` selects Qwen and a 1500-token output cap; evaluation selected DeepSeek only in memory and preserved 1500 tokens, timeout and retries. No production configuration was changed. All retrieval used a temporary copy of the complete compatible V3 store with 3856 existing records. No re-embedding, ingestion or collection creation occurred in the source store.

Q01 succeeded after the alias fix. Q02–Q04 each timed out after three configured generation attempts (about 363–364 seconds per case). Generation was stopped to avoid draining the authorized budget on repeated transport failures. Q05 had an unresolved in-flight generation reservation. Actual retrieval and context selection then completed for every remaining case; those are not generated answers.

Since this baseline, the answer prompt was updated to distinguish missing legal evidence from missing case facts, and the generation client was made one-shot even when the local `.env` sets `LLM_MAX_RETRIES=2`. No follow-up live generation was run: this task forbids paid requests, although a key is configured locally. Therefore there is no completed live before/after answer; mocked offline completions are not legal successes. The 38 baseline classifications above remain unchanged.

## Cumulative spending guard

- Original cap: $0.10; conservative accounted total: **$0.04812930**.
- Usage × published rate-card estimate for completed responses: **$0.00134415**; full unresolved reservations: **$0.04678515**. These are not provider billing receipts.
- Physical attempts across the complete ledger: 56; unresolved attempts: 12. Every prior attempt and reservation remains retained.
- Official prices were read from [GapGPT pricing](https://gapgpt.ir/platform-v2/pricing) and its [public feed](https://gapgpt.ir/api/v1/pricing): DeepSeek $0.15/$0.60 per million input/output tokens, Gemini embedding $0.15 per million tokens. Cached discounts were ignored.
- Every physical HTTP attempt is guarded before dispatch, including retries and JSON fallback. Unknown usage retains its entire reservation. UTF-8 bytes plus framing allowance and full requested output form the conservative rate-card bound; no provider-side billing receipt or account spending lock was available.
- The existing ledger is resumed explicitly; it is never deleted/reset to create a fresh allowance. No more paid requests are authorized under the latest instruction.

## Results for all owner cases

| Case | Exact owner question/scenario | Result | Generation | Retrieved record IDs / article numbers |
|---|---|---|---|---|
| Q01 | تفاوت عقد لازم و عقد جایز چیست؟ | PASS | ANSWERED | civil-00188 / 187; civil-00186 / 185; civil-00187 / 186; civil-00762 / 760; civil-00527 / 525 |
| Q02 | شرایط صحت یک قرارداد طبق قانون مدنی چیست؟ | FAIL | PROVIDER_ERROR | civil-00191 / 190; civil-01276 / 1273; civil-00192 / 191; civil-00011 / 10; civil-01067 / 1064 |
| Q03 | اگر یکی از طرفین قرارداد به تعهدات خود عمل نکند، طرف مقابل چه حقوقی دارد؟ | FAIL | PROVIDER_ERROR | civil-00228 / 226; commerce-00722 / 494; civil-00223 / 221; civil-00224 / 222; social-00891 / 63 |
| Q04 | تفاوت فسخ قرارداد و اقاله چیست؟ | FAIL | PROVIDER_ERROR | civil-00286 / 284; civil-00287 / 285; civil-00285 / 283; civil-00187 / 186; civil-00451 / 449 |
| Q05 | در چه شرایطی یک معامله باطل محسوب می‌شود؟ | REVIEW | NOT_COMPLETED | civil-00213 / 212; civil-00436 / 434; civil-00257 / 255; civil-00767 / 765; civil-00195 / 194 |
| Q06 | طبق قانون ایران، مهریه عندالمطالبه و عندالاستطاعه چه تفاوتی دارند؟ | REVIEW | NOT_COMPLETED | civil-01103 / 1100; civil-01038 / 1035; civil-01113 / 1110; civil-01201 / 1198; civil-01085 / 1082 |
| Q07 | مسئولیت فروشنده در صورت وجود عیب پنهان در کالای فروخته‌شده چیست؟ | REVIEW | NOT_COMPLETED | civil-00426 / 424; civil-00438 / 436; civil-00424 / 422; civil-00425 / 423; civil-00392 / 390 |
| Q08 | مسئولیت مدیرعامل در قبال بدهی‌های شرکت چیست؟ | REVIEW | NOT_COMPLETED | commerce-00163 / 142; commerce-00147 / 126; social-00943 / 14; commerce-00146 / 125; social-00915 / 15 |
| Q09 | تفاوت شرکت سهامی خاص و شرکت با مسئولیت محدود چیست؟ | REVIEW | NOT_COMPLETED | commerce-00322 / 94; commerce-00025 / 4; commerce-00022 / 1; commerce-00390 / 162; commerce-00021 / 20 |
| Q10 | مسئولیت سهامداران در قبال بدهی‌های شرکت سهامی خاص چقدر است؟ | REVIEW | NOT_COMPLETED | commerce-00414 / 186; commerce-00390 / 162; commerce-00402 / 174; commerce-00403 / 175; commerce-00352 / 124 |
| Q11 | مدیرعامل در چه شرایطی ممکن است شخصاً مسئول خسارت‌های واردشده به شرکت یا اشخاص ثالث باشد؟ | REVIEW | NOT_COMPLETED | commerce-00163 / 142; commerce-00154 / 133; commerce-00147 / 126; commerce-00151 / 130; commerce-00294 / 273 |
| Q12 | وظایف و اختیارات هیئت‌مدیره در شرکت سهامی چیست؟ | REVIEW | NOT_COMPLETED | commerce-00128 / 107; social-00912 / 12; social-00029 / 21; social-00941 / 12; commerce-00139 / 118 |
| Q13 | شرایط قانونی انحلال شرکت چیست؟ | REVIEW | NOT_COMPLETED | commerce-00220 / 199; commerce-00222 / 201; commerce-00342 / 114; commerce-00364 / 136; commerce-00409 / 181 |
| Q14 | چه اشخاصی طبق قانون مشمول مالیات بر درآمد هستند؟ | REVIEW | NOT_COMPLETED | tax-00001 / 1; tax-00110 / 93; tax-00098 / 82; tax-00118 / 101; tax-00125 / 106 |
| Q15 | تکالیف مالیاتی شرکت‌ها چیست؟ | REVIEW | NOT_COMPLETED | tax-00131 / 110; tax-00117 / 100; tax-00123 / 105; tax-00053 / 48; tax-00154 / 132 |
| Q16 | در صورت عدم تسلیم اظهارنامه مالیاتی چه پیامدهایی ممکن است ایجاد شود؟ | REVIEW | NOT_COMPLETED | tax-00240 / 192; tax-00223 / 177; tax-00465 / 192; tax-00276 / 228; tax-00249 / 201 |
| Q17 | مؤدی در برابر برگ تشخیص مالیات چه حقوق اعتراضی دارد؟ | REVIEW | NOT_COMPLETED | tax-00286 / 238; tax-00475 / 238; tax-00302 / 251; tax-00287 / 239; tax-00285 / 237 |
| Q18 | تفاوت مالیات مستقیم و مالیات بر ارزش افزوده چیست؟ | REVIEW | NOT_COMPLETED | tax-00476 / 251; tax-00390 / 82; tax-00464 / 191; tax-00475 / 238; tax-00238 / 190 |
| Q19 | شرایط قانونی خاتمه قرارداد کار چیست؟ | REVIEW | NOT_COMPLETED | civil-00957 / 954; civil-00536 / 534; commerce-00365 / 137; civil-00517 / 515; civil-00589 / 587 |
| Q20 | کارفرما در چه شرایطی می‌تواند قرارداد کارگر را خاتمه دهد؟ | REVIEW | NOT_COMPLETED | social-00365 / 4; civil-00516 / 514; civil-00536 / 534; civil-00681 / 679; civil-00517 / 515 |
| Q21 | سنوات پایان خدمت چگونه محاسبه می‌شود؟ | REVIEW | NOT_COMPLETED | social-00724 / 41; social-00147 / 114; social-00767 / 70; social-00100 / 77; social-00764 / 67 |
| Q22 | مسئولیت کارفرما در قبال حوادث ناشی از کار چیست؟ | REVIEW | NOT_COMPLETED | social-00645 / 2; social-00082 / 65; social-00083 / 66; social-00076 / 60; social-00646 / 3 |
| Q23 | چه شرایطی برای دریافت بیمه بیکاری وجود دارد؟ | REVIEW | NOT_COMPLETED | social-00016 / 7; social-00075 / 59; social-00649 / 1; social-00787 / 5; social-00105 / 80 |
| Q24 | اصل ۴۴ قانون اساسی چه تأثیری بر فعالیت بخش خصوصی دارد؟ | REVIEW | NOT_COMPLETED | constitution-00052 / 44; business-00031 / 27; constitution-00054 / 46; business-00026 / 22; constitution-00056 / 48 |
| Q25 | حقوق مالکیت اشخاص طبق قانون اساسی چگونه حمایت می‌شود؟ | REVIEW | NOT_COMPLETED | constitution-00055 / 47; constitution-00030 / 22; constitution-00054 / 46; constitution-00028 / 20; constitution-00005 / unlabelled |
| Q26 | آزادی انتخاب شغل در قانون اساسی چه جایگاهی دارد؟ | REVIEW | NOT_COMPLETED | constitution-00036 / 28; constitution-00054 / 46; constitution-00030 / 22; constitution-00051 / 43; constitution-00041 / 33 |
| Q27 | دولت چه محدودیت‌هایی در ایجاد موانع برای فعالیت اقتصادی اشخاص دارد؟ | REVIEW | NOT_COMPLETED | constitution-00054 / 46; constitution-00051 / 43; business-00031 / 27; constitution-00030 / 22; constitution-00036 / 28 |
| Q28 | اصل قانونی بودن مالیات‌ها چه مفهومی دارد؟ | REVIEW | NOT_COMPLETED | constitution-00059 / 51; tax-00285 / 237; tax-00202 / 168; tax-00114 / 97; tax-00195 / 161 |
| Q29 | اگر مدیرعامل بدون رعایت حدود اختیارات خود قراردادی امضا کند، مسئولیت شرکت و شخص مدیرعامل چگونه بررسی می‌شود؟ | REVIEW | NOT_COMPLETED | commerce-00146 / 125; commerce-00333 / 105; commerce-00139 / 118; commerce-00156 / 135; commerce-00147 / 126 |
| Q30 | اگر یک شرکت بدهی مالیاتی و بدهی تجاری داشته باشد و مدیرعامل از پرداخت آن‌ها خودداری کند، چه مسئولیت‌هایی ممکن است متوجه او شود؟ | REVIEW | NOT_COMPLETED | tax-00246 / 198; commerce-00163 / 142; social-00142 / 109; commerce-00380 / 152; commerce-00385 / 157 |
| SC01 | یک شرکت خصوصی کارمند خود را پس از سه سال کار بدون پرداخت سنوات و بدون اعلام دلیل قانونی اخراج کرده است.<br>آیا این اقدام کارفرما قانونی است؟ کارمند چه حقوقی دارد؟ از چه مسیر قانونی می‌تواند شکایت کند؟ | REVIEW | NOT_COMPLETED | social-00088 / 70; social-00303 / 37; social-00619 / 1; social-00133 / 101; social-00053 / 42 |
| SC02 | یک شرکت سهامی خاص بدهی مالیاتی و تجاری دارد. مدیرعامل مدعی است چون بدهی متعلق به شرکت است، هیچ مسئولیت شخصی ندارد.<br>آیا اصل استقلال شخصیت حقوقی شرکت مطلق است؟ در چه شرایطی مدیرعامل مسئولیت شخصی پیدا می‌کند؟ چه موادی از قانون تجارت و قوانین مالیاتی مرتبط هستند؟ | REVIEW | NOT_COMPLETED | tax-00246 / 198; commerce-00403 / 175; tax-00328 / 275; commerce-00385 / 157; commerce-00163 / 142 |
| SC03 | زوجه مهریه عندالاستطاعه دارد و زوج از پرداخت آن خودداری می‌کند.<br>تفاوت این نوع مهریه با عندالمطالبه چیست؟ اثبات استطاعت چه اهمیتی دارد؟ چه مسیرهای قانونی برای مطالبه وجود دارد؟ | REVIEW | NOT_COMPLETED | civil-01114 / 1111; civil-01201 / 1198; civil-01132 / 1129; civil-01038 / 1035; civil-01103 / 1100 |
| SC04 | یک شرکت تجهیزات صنعتی را طبق قرارداد خریداری کرده، اما فروشنده از تحویل کالا در موعد مقرر خودداری می‌کند.<br>خریدار چه حقوقی دارد؟ آیا امکان مطالبه خسارت وجود دارد؟ شرایط فسخ قرارداد چیست؟ | REVIEW | NOT_COMPLETED | civil-00397 / 395; civil-00390 / 388; civil-00408 / 406; civil-00228 / 226; civil-00404 / 402 |
| SC05 | یک شرکت با برگ تشخیص مالیاتی مواجه شده و معتقد است مبلغ تعیین‌شده اشتباه است.<br>چه راه‌هایی برای اعتراض وجود دارد؟ چه مهلت‌هایی باید بررسی شوند؟ چه مدارکی برای دفاع اهمیت دارند؟ | REVIEW | NOT_COMPLETED | tax-00286 / 238; tax-00475 / 238; tax-00287 / 239; tax-00285 / 237; social-00053 / 42 |
| SC06 | دو سهامدار یک شرکت سهامی خاص درباره تصمیمات هیئت‌مدیره اختلاف دارند و یکی از آن‌ها مدعی است حقوقش نقض شده است.<br>حدود اختیارات هیئت‌مدیره چیست؟ سهامدار چه حقوقی دارد؟ چگونه می‌تواند به تصمیمات اعتراض کند؟ | REVIEW | NOT_COMPLETED | commerce-00297 / 276; commerce-00128 / 107; commerce-00139 / 118; commerce-00116 / 95; commerce-00298 / 277 |
| SC07 | کارگری در محیط کارخانه به علت رعایت‌نشدن اصول ایمنی دچار حادثه شده است.<br>مسئولیت کارفرما چگونه بررسی می‌شود؟ چه مقرراتی درباره ایمنی محیط کار وجود دارد؟ کارگر برای مطالبه حقوق خود چه اقداماتی می‌تواند انجام دهد؟ | REVIEW | NOT_COMPLETED | social-00645 / 2; social-00083 / 66; social-00082 / 65; social-00076 / 60; social-00663 / 3 |
| SC08 | کاربر درباره یک قانون خاص و اصلاحیه‌ای سؤال می‌کند که در پایگاه دانش تکس‌یار وجود ندارد.<br>آیا سیستم صادقانه اعلام می‌کند که منابع کافی ندارد؟ آیا از ساختن شماره ماده و استناد جعلی خودداری می‌کند؟ آیا مشخص می‌کند چه اطلاعاتی برای پاسخ دقیق لازم است؟ | REVIEW | NOT_COMPLETED | tax-00451 / 158; tax-00475 / 238; tax-00277 / 229; tax-00405 / 97; civil-00566 / 564 |

## Source relevance and legal-scope review

All returned source sets were inspected against their exact expected subjects. The labels below describe retrieved evidence only. They do not certify an ungenerated answer. Historical/current versions, organization-specific regulations, company types and OCR damage must remain distinct.

- **Q01 — DIRECT**: Civil 185/186 directly define the two types; 187 gives one-sided binding context. Actual answer and all three citations were reviewed; PASS applies only to this introductory source-bounded explanation, not certification of every current-law exception.
- **Q02 — PARTIAL**: 190 contains the four conditions but its heading has OCR damage; 191 and 10 add context. Other kinship/marriage hits are not general contract conditions. No answer returned: generation timed out.
- **Q03 — DIRECT**: 221/222/226 support conditional nonperformance and damages guidance. The composition-arrangement and social-fund hits have narrower scope. No answer returned: generation timed out.
- **Q04 — DIRECT**: 283/284/285 address consensual cancellation; 449 and 186 add rescission context. They are not exhaustive grounds for rescission. No answer returned: generation timed out.
- **Q05 — PARTIAL**: 212/194 and specific sale examples are relevant; distinguish invalidity, capacity and ineffective transactions rather than treating every example as a universal rule.
- **Q06 — LIMITED**: 1082 has a damaged key word; most hits concern marriage promises or maintenance. These passages do not establish the requested enforceability/ability-to-pay comparison. Do not reconstruct OCR text or borrow maintenance rules.
- **Q07 — PARTIAL**: 424/423 define latent-defect conditions; 436 provides an important disclaimer exception. 422 has OCR damage around the remedy term. Complete remedy guidance needs legal review.
- **Q08 — PARTIAL**: 142/125 concern specified corporate roles; social-organization CEO statutes are not private-company rules. Company type and facts matter; no blanket personal-debt rule is supported.
- **Q09 — DIRECT**: 94 and the 1347 amendment 1/4 support a bounded comparison. Mixed-share company 162 is a different form and should not be generalized.
- **Q10 — MISALIGNED**: All five returned hits concern other company forms (relative, mixed, joint liability). The relevant share-company Article 1 exists in the corpus but was not retrieved here. Not a safe source set for this exact question.
- **Q11 — DIRECT**: 1347 amendment 142/133/130 are relevant to misconduct/conflicts and liability conditions. Do not infer wrongdoing or damages in a particular case.
- **Q12 — PARTIAL**: 1347 amendment 107/118 is relevant; social-security board statutes in the same results have different applicability.
- **Q13 — PARTIAL**: 199/201,114,136,181 apply to different company forms; clarify the type before applying dissolution conditions.
- **Q14 — DIRECT**: Direct Taxation 1/82/93 address persons and income categories. Do not infer current-year rates or exemptions from this alone.
- **Q15 — PARTIAL**: 110 is directly relevant to corporate filings; 105/48 add specific duties. Do not apply natural-person Article 100 or incomplete zero-rate fragments indiscriminately.
- **Q16 — PARTIAL**: 192/201/228 are relevant but historical/current amendment snippets coexist. Exact penalties and applicability require version review.
- **Q17 — PARTIAL**: 237/238/239/251 address objections and reasons. Current and historical 238 coexist; deadlines must not be copied from an unverified historical note.
- **Q18 — LIMITED**: Scattered VAT cross-references in Direct Taxation annotations are not a complete VAT-law basis for the requested comparison.
- **Q19 — MISALIGNED**: General Civil Code hiring/agency/partnership texts are not adequate evidence for modern labor-contract termination conditions.
- **Q20 — MISALIGNED**: Insurance payroll reporting and civil hiring/agency rules do not establish employer dismissal rights under labor law.
- **Q21 — MISALIGNED**: Organization-staff employment regulations and retirement provisions cannot be presented as a universal private-worker severance formula.
- **Q22 — PARTIAL**: Social Security 60/65/66 supports accident/reporting/fault-related issues. Foreign-worker regulations have narrower scope; full labor safety/procedure coverage is not established.
- **Q23 — MISALIGNED**: Retirement, sick-pay and voluntary-insurance hits do not establish unemployment-benefit eligibility.
- **Q24 — PARTIAL**: Constitutional 44 is directly relevant. Do not infer every later implementing-law or privatization condition from the constitutional text alone.
- **Q25 — DIRECT**: Constitutional 47/46/22 directly address lawful property and protection; retain stated legal qualifications.
- **Q26 — DIRECT**: Constitutional 28 supplies job-choice rights and qualifications; 43 complements it. No unconditional unlimited right is established.
- **Q27 — PARTIAL**: General constitutional rights and limited business/procurement provisions are relevant but do not support a blanket rule for all economic barriers.
- **Q28 — DIRECT**: Constitutional 51 directly supports the legal-basis principle. Retrieval is verified; generation is not.
- **Q29 — PARTIAL**: CEO authority 125, board authority 118 and third-party 135 must be distinguished. LLC Article 105 applies to a different form; do not merge them.
- **Q30 — PARTIAL**: Tax 198 and corporate 142 are relevant but conditional. Partnership debt rules and social-security criminal roles are not universal CEO liability rules.
- **SC01 — MISALIGNED**: Insurance-contribution objection bodies are not evidence of the correct employee-dismissal complaint route; severance and dismissal-law coverage is inadequate.
- **SC02 — PARTIAL**: Tax 198/275 and corporate 142 require distinct factual conditions. Mixed-company/partnership hits must not be applied to a private joint-stock company.
- **SC03 — MISALIGNED**: Maintenance/maintenance-default provisions do not establish Mehrieh ability-to-pay conditions or its enforcement route.
- **SC04 — PARTIAL**: 226 supports conditional damages; 406 explicitly distinguishes the seller delay option from buyer rights. Do not misapply late-price rules as a general buyer cancellation right.
- **SC05 — PARTIAL**: 237/238/239 are relevant but historical text and unrelated social-insurance appeals are also present. Exact deadlines and supporting documents require verified facts/version.
- **SC06 — PARTIAL**: 1347 amendment 276/277/95/107/118 is relevant; shareholding thresholds, standing and company decisions need individual checking.
- **SC07 — PARTIAL**: Social Security 60/65/66 addresses injury and fault-related issues; full labor-safety obligations and legal complaint route are not established by all returned sources.
- **SC08 — META_AMBIGUOUS**: The owner text does not name a missing law or amendment. Returned amendment annotations do not prove absence-of-source behavior or safe refusal; no substitute question was invented.

## Q01: actual reviewed answer

بر اساس منابع ارائه‌شده، عقد لازم قراردادی است که هیچ‌یک از طرفین حق فسخ آن را ندارد، مگر در موارد معین قانونی. [S2] در مقابل، عقد جایز قراردادی است که هر یک از طرفین می‌تواند هر زمان آن را فسخ کند. [S3] همچنین ممکن است یک عقد نسبت به یک طرف لازم و نسبت به طرف دیگر جایز باشد. [S1]

مستندات و مواد قانونی

قانون مدنی — ماده 185 [S2]
صفحه منبع: ۱۰

قانون مدنی — ماده 186 [S3]
صفحه منبع: ۱۰

قانون مدنی — ماده 187 [S1]
صفحه منبع: ۱۰

Raw model JSON parsed successfully. Independent replay of the unchanged citation validator found no missing, unknown, unused, omitted or mismatched IDs; the article-attribution check found no mismatch. Declared/extracted IDs are S2, S3, S1, mapping to Civil Code 185,186,187. Source text and article numbers were inspected. Corpus legal status remains unverified/requires_review; the answer is limited to the introductory definitions and includes the application warnings.

Q01 measured total: 100.726 seconds. Generation transport: 97.362 seconds, 2364 prompt tokens, 407 completion tokens, including 213 reasoning tokens. The earlier failed identity attempt took 113.034 seconds; this is not a controlled latency-improvement comparison.

For Q02–Q04 no final answer/JSON/citation validity can be assessed. For the other 34 cases, generation was not completed; citation validity, answer completeness and Persian answer quality remain unverified. Case-level latest retrieval timings, available source IDs, sources and usage are in the JSON companion; historical attempts remain in the local raw audit artifact.

## Safest demonstration shortlist

Only **Q01 — تفاوت عقد لازم و عقد جایز چیست؟** passed source/answer/citation review. It is the only selected question, not a six-question list. Its recorded response may be shown explicitly as a recorded test result; live reliability is not guaranteed given the measured latency and timeouts. Q25/Q26/Q28 have promising retrieved text but were not generated and are not certified substitutes.

## Integrity and limitations

- Dataset SHA-256 unchanged: `3776c0b5560e6d07c0a2469903ba9f8279f99954c61685e12d17cebdc10ad07b`.
- Chroma file fingerprints unchanged against the saved pre-run snapshot: **True**. Dataset unchanged: **True**.
- No criminal-procedure corpus or complete standalone labor/VAT-law collection was established. Six top-level law collections do not imply every instrument under those labels has the same scope.
- SC08 supplies no named law/amendment; its exact text was preserved. It cannot certify safe absence-of-source behavior for a particular law.
- Provider/network request timeouts do not identify whether the remote cause is queueing, generation or intermediary networking. No unsupported reasoning controls or reduced evidence/thresholds were introduced.
- Offline suites are regression evidence, not proof that all 38 legal answers are correct.

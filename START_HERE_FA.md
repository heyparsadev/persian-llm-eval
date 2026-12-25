# از اینجا شروع کن

این پروژه یک بنچمارک فارسی ایرانی برای مدل‌های زبانی است: ۵۴۴ سوال در
۲۱ تِرَک (دانش عمومی، فرهنگ، خوانش متن، پیروی از دستور، استدلال، ریاضی،
تعارف، اصطلاحات، و حالا کارهای روزمره، خلاقانه و چالشی)، اسکورینگ خودکار و
یک leaderboard فعال با نتایج مدل‌های فرانتیر مثل Claude 4.x و GPT-5/5.5.

## ساده‌ترین راه اجرا

روی macOS کافیست روی این فایل دابل‌کلیک کنی:

```text
RUN_ME.command
```

این کار خودش تست‌ها را اجرا می‌کند، دیتاست را اعتبارسنجی می‌کند، یک
اجرای آزمایشی با backend ساختگی (`mock`) می‌سازد، و یک leaderboard
نمونه تولید می‌کند. اگر همه چیز درست باشد، در ترمینال پیام موفقیت
می‌بینی و صفحه‌ی نمونه (`demo/index.html`) باز می‌شود. عددهای این صفحه
ساختگی‌اند؛ نتایج واقعی دست نمی‌خورند.

پایتون ۳٫۱۰ یا بالاتر لازم است. پایتونی که خود مک دارد قدیمی‌تر است؛ اگر
نسخه‌ی مناسبی پیدا نشود، همان پنجره نشانی نصب را نشان می‌دهد.

## نتایج فعلی

۲۳ اجرا از مدل‌های Claude 4.x و GPT-5/5.5 روی splitهای عمومی و سخت، و از
مهر ۱۴۰۵، ۲۸ اجرای Claude Opus 5.5 و Sonnet 5.5 روی هر چهار split منتشر
شده‌اند. در دی ۱۴۰۵، ۱۰۵ اجرای Fable 5.2، Opus 5.6، Sonnet 5.6 و Haiku 5.5 در
همه‌ی سطح‌های فکرشان، روی هر پنج split، اضافه شد. خلاصه‌ی فارسی نتایج در
[`README_FA.md`](README_FA.md) است و جدول کامل اینجا:

- [`docs/BENCHMARK_REPORT.md`](docs/BENCHMARK_REPORT.md) — گزارش کامل
  با per-track و bootstrap CI.
- [`leaderboard/leaderboard.csv`](leaderboard/leaderboard.csv) — جدول
  قابل باز کردن در اکسل.

## split جدید: «کاربردی» (practical)

۱۵۰ سوال تازه در ۶ ترک که به کارهای واقعی کاربر ایرانی نزدیک‌ترند:
نامه و پیامک و تغییر لحن رسمی/محاوره، متن تایپ‌شده با کیبورد اشتباه،
فینگلیش، غلط املایی و نیم‌فاصله، تاریخ شمسی و میلادی، مبلغ چک به حروف،
تومان و ریال، استخراج اطلاعات از آگهی دیوار و پیامک بانک به JSON، تعارف
و جمله‌های اجتماعی، ترجمه‌ی طبیعی اصطلاح‌ها، و بازی‌های زبانی مثل توشیح،
حذف یک حرف، قافیه، جابه‌جایی حروف، چیستان و حساب ابجد.

## split جدید: «چالشی» (challenge)

۱۰۰ سوال در ۵ ترک که برای مدل‌های نسل جدید هم سخت بمانند و آگاهی را
بسنجند، نه فقط حافظه را:

- پرسش با پیش‌فرض غلط: «چرا فردوسی گلستان را نوشت؟»
- پرسشی که جوابش در متن نیست
- همه‌ی معناهای «شیر» و «مهر» بدون اِعراب، و تشخیص طعنه
- دانش زنجیروار درباره‌ی ادبیات و تاریخ و جغرافیای ایران، و نسبت‌هایی مثل
  جاری و باجناق
- بازی‌های سخت با کلمه: جمله‌ای که از آخر به اول همان باشد، توشیح همراه با
  قافیه، و شمردن نقطه‌ها

سوال‌های هر دو split فعلاً در وضعیت `pending_review` هستند و باید یک
فارسی‌زبان آن‌ها را بازبینی کند. جزئیات، تخمین هزینه و برنامه‌ی بعدی در
[`docs/ROADMAP_FA.md`](docs/ROADMAP_FA.md).

## کلیدهای API

برای اجرای مدل‌های واقعی کلید لازم است. ساده‌ترین راه این است که در پوشه‌ی
پروژه فایلی به نام `.env` بسازی و کلیدها را در آن بگذاری، هر کدام در یک خط:

```text
ANTHROPIC_API_KEY=...
OPENROUTER_API_KEY=...
```

برنامه خودش این فایل را می‌خواند. فایل `.env` وارد گیت نمی‌شود؛ کلید را جای
دیگری (چت، ایمیل، کد) نگذار. راه دیگر `export` در ترمینال است که در مثال‌های
پایین آمده.

## اجرای مدل‌ها با OpenRouter (پیشنهادی)

با یک کلید OpenRouter به مدل‌های شرکت‌های مختلف دسترسی داری (GPT-6 Astra و Sol
و Luna، Gemini، Grok، DeepSeek، Qwen و …). مدل‌های Claude را با API خود
Anthropic اجرا کن که در بخش بعد آمده و نصف قیمت تمام می‌شود:

```bash
pip install -e .
export OPENROUTER_API_KEY=sk-or-...

# یک مدل روی split کاربردی
persian-eval run --model openai/gpt-6.2-sol --backend openrouter \
  --reasoning-effort none --max-new-tokens 4096 --concurrency 6 \
  --data data/persian_eval_v1.practical.jsonl \
  --output results/gpt-6.2-sol.practical.json

# کل ماتریس مدل‌ها (configs/openrouter_models.json)
python scripts/run_matrix.py --estimate  # تخمین هزینه، بدون کلید
python scripts/run_matrix.py --dry-run   # برنامه و قیمت‌های زنده
python scripts/run_matrix.py
```

اگر اجرا وسط کار قطع شد، همان دستور را دوباره بزن؛ سوال‌هایی که جواب
گرفته‌اند دوباره پرسیده نمی‌شوند. هزینه‌ی واقعی هر اجرا (به دلار) در
فایل نتیجه ثبت می‌شود.

## فقط Claude، مستقیم با API انتروپیک (Batch، نصف قیمت)

ماتریس [`configs/anthropic_models.json`](configs/anthropic_models.json)
در مرحله‌ی اول Opus 5.5 را در سطح‌های فکر low، medium و high و Sonnet 5.5 را
بدون فکر و در همین سه سطح اجرا می‌کند. در دی ۱۴۰۵ Fable 5.2، Opus 5.6،
Sonnet 5.6 و Haiku 5.5 هم اضافه شدند و در همه‌ی سطح‌های فکر، از low تا max، اجرا
شدند (جواب‌های ۲۱ ردیف روی هر پنج split روی هم ۴۲٫۱۲ دلار، بدون هزینه‌ی داوری
«کوچه»). هر اجرا یک Message Batch است که نصف قیمت حساب می‌شود:

```bash
export ANTHROPIC_API_KEY=...
python scripts/run_matrix.py --config configs/anthropic_models.json --estimate
# اول یک اجرای آزمایشی ارزان (۲۰ سوال چالشی برای هر ردیف، حدود ۲ دلار)
python scripts/run_matrix.py --config configs/anthropic_models.json \
  --splits challenge --max-items 20 --results-dir results/pilot
python scripts/run_matrix.py --config configs/anthropic_models.json
```

تخمین هزینه و جزئیات در بخش ۴ [`docs/ROADMAP_FA.md`](docs/ROADMAP_FA.md).

## اجرای مستقیم با API یا GPU خودت

با کلید Anthropic یا OpenAI:

```bash
export ANTHROPIC_API_KEY=...
persian-eval run --model claude-sonnet-4-6 --backend anthropic \
  --data data/persian_eval_v1.public_eval.jsonl \
  --output results/claude-sonnet-4-6.public_eval.json
```

با مدل open-weight روی GPU خودت (نیاز به `pip install -e ".[hf]"`):

```bash
persian-eval run --model PartAI/Dorna2-Llama3.1-8B-Instruct --backend hf \
  --data data/persian_eval_v1.public_eval.jsonl \
  --output results/dorna2.json
```

## مشارکت

- اضافه‌کردن سوال جدید یا اصلاح موجود:
  [`CONTRIBUTING_DATASET.md`](CONTRIBUTING_DATASET.md)
- اضافه‌کردن کد یا backend جدید:
  [`CONTRIBUTING.md`](CONTRIBUTING.md)
- ارسال نتیجه‌ی مدل خودت برای leaderboard:
  [`SUBMISSION.md`](SUBMISSION.md)

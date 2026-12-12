<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: محرك ذكاء Git و AST محلي" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>يخبرك git diff أن التغيير آمن. لكن Athena يفحص جميع المستدعين.</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.hi.md">हिन्दी</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.fr.md">Français</a> |
  <strong>العربية</strong> |
  <a href="README.pt.md">Português</a> |
  <a href="README.ru.md">Русский</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#كيف-يعمل"><img alt="ملخص قدرات Athena" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="../../assets/badges/ci.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="../../assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="../../assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="../../assets/badges/activity.svg" /></a>
  <a href="../../LICENSE"><img alt="License" src="../../assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven MCP Score" src="../../assets/badges/m8ven.svg" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="../../assets/badges/xerj.svg" height="20" /></a>
</p>

## نظرة عامة

Athena هو أداة سطر أوامر وخادم MCP يعمل محلياً بالكامل لاكتشاف التغييرات الكاسرة في واجهات البرمجة قبل وصولها إلى الفرع الرئيسي. يقوم برسم خريطة لكل مستدعٍ متأثر، وتطبيق إصلاحات حتمية آمنة عندما تكون النية واضحة، والتحقق من النتيجة عبر المترجمات والاختبارات الحقيقية. وللتغييرات الدلالية، يسلم Athena سياقاً محدوداً ومعزولاً لنموذج الذكاء الاصطناعي، ويعيد الملفات بتطابق تام بالبايت إذا فشل التحقق.

كل شيء يعمل على جهازك المحلي. لا يوجد رفع للسحابة ولا قواعد بيانات متجهية.

**القدرات الرئيسية**

- **اكتشاف التغييرات الكاسرة** عبر 14 لغة برمجة باستخدام Python `ast` و Tree-sitter مع نطاق التأثير الكامل.
- **اختيار الاختبارات المتأثرة** مرتبة حسب الرموز المعدلة ومستدعيها.
- **إصلاحات حتمية آمنة** لإعادة الهيكلة الميكانيكية مع صفر تعديلات خاطئة في التجارب الواقعية.
- **إصلاح بمساعدة الذكاء الاصطناعي** عبر نماذج Ollama المحلية أو أي نقطة OpenAI متوافقة أو `handoff` عبر MCP بدون مفاتيح API.
- **تحقق صارم (Fail-Closed)** لا يعطي نتيجة نجاح إلا عند تشغيل المترجمات والاختبارات ونجاحها فعلياً.
- **تراجع دقيق بالبايت** يحافظ على نهايات الأسطر و BOM والتعديلات غير الملتزمة.

## التثبيت

يتطلب Python 3.13 أو أحدث و Git.

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

## البدء السريع

```bash
athena map .
athena graph . --query "auth"
athena check --staged
athena breaking-changes . --base main --target HEAD
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## كيف يعمل

```mermaid
flowchart LR
    Map["الخريطة والمخطط"] --> Detect["اكتشاف التغييرات"]
    Detect --> Fix["إصلاح حتمي أو AI"]
    Fix --> Verify["تحقق أو تراجع"]
```

1. **الخريطة:** يفهرس `athena map` و `athena graph` الصادرات ونقاط الاستدعاء في `.athena/graph.json`.
2. **الاكتشاف:** يحدد `athena breaking-changes` الرموز المحذوفة والمعاملات الإلزامية الجديدة والاستيرادات القديمة ومراجع قوالب YAML/Jinja.
3. **الإصلاح:** يطبق `athena fix` التصحيحات الآمنة فقط، وإذا فشل التصحيح الميكانيكي يتراجع ويسلم المهمة للذكاء الاصطناعي.
4. **التحقق:** يشغل `athena verify-fix` الأدوات الحقيقية (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) ولا يعطي نجاحاً زائفاً أبداً.

**اللغات المدعومة:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby, Scala.

## الإصلاح بمساعدة الذكاء الاصطناعي

```bash
athena repair . --base main --target WORKING_TREE --provider handoff
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

## تكامل MCP و CI

يوفر Athena عدد 18 أداة MCP و 6 موارد و 4 قوالب سير عمل عبر `stdio` أو HTTP محلي.

```bash
athena init-mcp cursor
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.1
```

## نتائج الأداء (Benchmarks)

**النواة الحتمية (بدون ذكاء اصطناعي)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="نتائج النواة الحتمية لـ Athena" width="100%" />
</p>

**الإصلاح بمساعدة الذكاء الاصطناعي (النماذج المرجعية المختبرة)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="نتائج الإصلاح بالذكاء الاصطناعي لـ Athena" width="100%" />
</p>

## التوثيق

- [مرجع CLI](../../docs/cli-examples.md)
- [التقييم والمنهجية](../../docs/evaluation.md)
- [التكاملات: CI, Docker, MCP](../../docs/integrations.md)
- [سجل التغييرات](../../CHANGELOG.md)
- [سياسة الأمان](../../SECURITY.md)
- [دليل المساهمة](../../CONTRIBUTING.md)

## سجل النجوم

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## الرخصة

مرخص تحت [رخصة Apache 2.0](../../LICENSE). الصيانة بواسطة Aaryan Rawat.

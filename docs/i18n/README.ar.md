<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: ذكاء Git و AST محلي أولاً" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>امنع Claude Code و Cursor من كسر الاستدعاءات بصمت أو حذف الاختبارات لتزييف نجاح البناء.</em>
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
  <a href="#كيف-يعمل"><img alt="ملخص Athena" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/athena-mcp/"><img alt="PyPI" src="https://img.shields.io/pypi/v/athena-mcp?style=flat-square&color=111827&label=pypi" /></a>
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/ci.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/activity.svg" /></a>
  <a href="../../LICENSE"><img alt="License" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven MCP Score" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/m8ven.svg" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/xerj.svg" height="20" /></a>
  <a href="https://glama.ai/mcp/servers/aaryanrwt/athena"><img alt="Glama MCP Score" src="https://glama.ai/mcp/servers/aaryanrwt/athena/badges/score.svg" height="20" /></a>
</p>

## عرض عملي

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="عرض عملي لـ Athena CLI مدته 50 ثانية" width="100%" />
</p>

## نظرة عامة

تعيد تسمية دالة واحدة. يبدو `git diff` من سطرين فقط، ولكن بعد ثلاثة ملفات يتعطل الإنتاج.

```diff
# shop/pricing.py (يبدو آمناً في المراجعة)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (لم يُفتح أبداً، يتعطل وقت التشغيل)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** هو خادم MCP وأداة CLI تعمل محلياً أولاً كحاجز أمان لوكلاء البرمجة بالذكاء الاصطناعي (Claude Code و Cursor و Claude Desktop و VS Code). يتتبع جميع الاستدعاءات المتأثرة عبر 14 لغة، يمنع التعديلات التي تضعف الاختبارات، يتحقق عبر المترجمات والاختبارات الحقيقية، ويعيد كل ملف بدقة 100% عند الفشل بدون أي رفع سحابي.

- **منع التحايل على الاختبارات:** حراس AST يرفضون حذف `assert` أو اختبارات smoke بدون assert (`def test_*`) أو `unittest` `self.assert*` أو إضافة `skip`/`xfail`.
- **اكتشاف جميع الاستدعاءات المكسورة:** تتبع AST عبر 14 لغة (0 أعطال عبر 160 التزاماً حقيقياً في `NVIDIA/SkillEvaluator` و 120 في OpenAI و Microsoft و Anthropic)، مع تنبيهات `**kwargs` و YAML/Jinja.
- **تشغيل الاختبارات المتأثرة فقط:** دقة استدعاء 98.55% (408/414) ضمن أعلى 20 اختباراً في `NVIDIA/SkillEvaluator`.
- **إصلاح آمن ومثبت فقط:** تعديلات حتمية (0 تعديلات خاطئة عبر 374 التزاماً) مع إصلاح ذكي محصور بالملفات المسموح بها.
- **تحقق fail-closed وتراجع كامل 100%:** لا نتائج خضراء وهمية، مع استرجاع كل بايت عند الفشل.

## مصمم لوكلاء البرمجة بالذكاء الاصطناعي

أضف Athena إلى Claude Desktop أو Cursor أو Claude Code في 10 ثوانٍ عبر `uvx`:

```json
{
  "mcpServers": {
    "athena": {
      "command": "uvx",
      "args": ["athena-mcp", "--allowed-root", "/path/to/your/repo"]
    }
  }
}
```

```bash
athena init-mcp claude-code --allowed-root /path/to/your/repo
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

## التثبيت

يتطلب Python 3.9+ (تم التحقق من 3.9 إلى 3.15) و Git.

```bash
pip install "athena-mcp[ast]"
pip install athena-mcp
uvx athena-mcp --allowed-root /path/to/your/repo
```

## بداية سريعة

```bash
athena map .
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## كيف يعمل

```mermaid
flowchart LR
    Map["خريطة الكود"] --> Detect["اكتشاف التغييرات"]
    Detect --> Fix["إصلاح آمن أو ذكي"]
    Fix --> Verify["تحقق أو تراجع"]
```

**14 لغة مدعومة:** Python و TypeScript و JavaScript و Go و Rust و C# و Java و Kotlin و Swift و PHP و C و C++ و Ruby و Scala.

## تكامل CI

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## الوثائق والترخيص

- [مرجع CLI](../cli-examples.md) · [التقييم](../evaluation.md) · [التكاملات](../integrations.md) · [سجل التغييرات](../../CHANGELOG.md) · [الأمان](../../SECURITY.md) · [المساهمة](../../CONTRIBUTING.md)
- مرخص بموجب [Apache 2.0](../../LICENSE). الصيانة: [Aaryan Rawat](https://github.com/aaryanrwt).

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: लोकल-फर्स्ट Git और AST इंटेलिजेंस" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Claude Code और Cursor को चुपचाप कॉलर्स तोड़ने या ग्रीन बिल्ड दिखाने के लिए टेस्ट हटाने से रोकें।</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <strong>हिन्दी</strong> |
  <a href="README.es.md">Español</a> |
  <a href="README.fr.md">Français</a> |
  <a href="README.ar.md">العربية</a> |
  <a href="README.pt.md">Português</a> |
  <a href="README.ru.md">Русский</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#यह-कैसे-काम-करता-है"><img alt="Athena विशेषताएँ" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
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

## डेमो

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Athena CLI 50 सेकंड का लाइव डेमो" width="100%" />
</p>

## परिचय

आप एक फ़ंक्शन का नाम बदलते हैं। आपका `git diff` केवल दो लाइनों का है, लेकिन तीन फ़ाइल दूर प्रोडक्शन टूट जाता है।

```diff
# shop/pricing.py (रिव्यू में बिल्कुल सुरक्षित दिखता है)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (कभी खोला नहीं गया, रनटाइम पर फेल)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** एक लोकल-फर्स्ट MCP सर्वर और CLI गार्डरेल है जिसे AI कोडिंग एजेंट्स (Claude Code, Cursor, Claude Desktop और VS Code) के लिए बनाया गया है। यह 14 भाषाओं में हर टूटे हुए कॉलर को पकड़ता है, टेस्ट कमज़ोर करने वाले एडिट्स को रोकता है, असली कंपाइलर और टेस्ट से सत्यापन करता है और फेल होने पर 100% बिट-दर-बिट रोलबैक करता है। सब कुछ आपके कंप्यूटर पर लोकल चलता है, बिना किसी क्लाउड अपलोड के।

- **एजेंट्स को टेस्ट चीटिंग से रोकें:** AST स्तर का गार्ड हटे हुए `assert`, 0-assert स्मोक टेस्ट (`def test_*`), `unittest` `self.assert*` और नकली `skip`/`xfail` मार्कर को रिजेक्ट करता है।
- **हर टूटे कॉलर को पकड़ें:** 14 भाषाओं में स्टैटिक AST कॉलर ट्रेसिंग (160 असली `NVIDIA/SkillEvaluator` कमिट्स और 120 OpenAI/Microsoft/Anthropic कमिट्स पर 0 क्रैश), साथ ही `**kwargs` और YAML/Jinja चेतावनी।
- **केवल ज़रूरी टेस्ट चलाएँ:** बदले गए सिंबल के आधार पर रैंक किए गए टेस्ट (156 `NVIDIA/SkillEvaluator` कमिट्स पर 98.55% टॉप-20 रिकॉल)।
- **केवल सुरक्षित बदलाव ही ऑटो-फिक्स करें:** सुरक्षित रिनेम और कीवर्ड-ओनली माइग्रेशन के लिए निर्धारणात्मक पैच (374 ऑडिट कमिट्स पर 0 गलत एडिट)।
- **नकली ग्रीन चेक पर कभी भरोसा न करें:** 13 लाइव लैंग्वेज टूलचेन पर सख्त फेल-क्लोज़्ड सत्यापन (0 फॉल्स ग्रीन)।
- **100% बिट-सटीक रोलबैक:** फेल होने पर हर फ़ाइल को हूबहू वापस लाता है।

**असली ओपन-सोर्स रिपॉज़िटरी में परिणाम:**
- **`openai/openai-agents-python@0d4a52b56`:** `usage_delta` हटाने पर 4 फ़ाइलों में **13 टूटे कॉलर** मिले। Athena ने सभी 13 पकड़े, 13/13 AST कॉल साइट ठीक कीं और टेस्ट फेल होने पर हर बाइट साफ रोलबैक किया।
- **`NVIDIA/SkillEvaluator` (लगातार 160 कमिट्स):** **0 क्रैश**, **99.56%** औसत AST कवरेज, **0 गलत ऑटो-एडिट**, **98.55% (408/414)** टॉप-20 टेस्ट रिकॉल और क्लीन-बेसलाइन AI रिपेयर में **5/6 (83.3%)** सफल सत्यापन। विवरण: [docs/evaluation.md](../evaluation.md)।

## AI कोडिंग एजेंट्स के लिए निर्मित

`uvx` के साथ 10 सेकंड में Claude Desktop, Cursor या Claude Code से जोड़ें (बिना `git clone` और बिना API key):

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
# Cursor, Claude Desktop, VS Code या Claude Code के लिए कॉन्फ़िग बनाएँ
athena init-mcp claude-code --allowed-root /path/to/your/repo

# सख्त read-only और वर्कस्पेस-जेल्ड MCP सर्वर चलाएँ
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

## इंस्टॉलेशन

Python 3.9 या नया (Python 3.9 से 3.15 तक सत्यापित) और Git आवश्यक है।

```bash
# अनुशंसित: PyPI से सभी 14 भाषाओं के Tree-sitter ग्रामर सहित इंस्टॉल करें
pip install "athena-mcp[ast]"

# हल्का इंस्टॉल (Pure Python पार्सर)
pip install athena-mcp

# uvx से बिना इंस्टॉल के सीधे MCP सर्वर चलाएँ
uvx athena-mcp --allowed-root /path/to/your/repo
```

पर्यावरण जांचने के लिए `athena doctor .` चलाएँ।

## त्वरित शुरुआत

```bash
athena map .
athena graph . --query "auth"

# ब्रेकिंग चेंजेस पकड़ें और स्टैटिक HTML ब्लास्ट-रेडियस मैप बनाएँ
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html

# सुरक्षित फिक्स प्रीव्यू करें और प्रभावित टेस्ट चुनें
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# असली कंपाइलर और टेस्ट से सत्यापित करें
athena verify-fix . --base main --target WORKING_TREE
```

## यह कैसे काम करता है

```mermaid
flowchart LR
    Map["मैप और ग्राफ"] --> Detect["ब्रेकिंग चेंजेस खोजें"]
    Detect --> Fix["फिक्स या AI रिपेयर"]
    Fix --> Verify["सत्यापन या रोलबैक"]
```

**समर्थित 14 भाषाएँ:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby और Scala।

## CI इंटीग्रेशन

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## दस्तावेज़ और योगदान

- [CLI संदर्भ](../cli-examples.md) · [मूल्यांकन](../evaluation.md) · [इंटीग्रेशन](../integrations.md) · [चेंजलॉग](../../CHANGELOG.md) · [सुरक्षा नीति](../../SECURITY.md) · [योगदान गाइड](../../CONTRIBUTING.md)

## लाइसेंस

[Apache 2.0 लाइसेंस](../../LICENSE) के अंतर्गत। मेंटेनर: [Aaryan Rawat](https://github.com/aaryanrwt)।

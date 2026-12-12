<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: लोकल-फर्स्ट Git और AST इंटेलिजेंस" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>आपका git diff कहता है कि कोड सुरक्षित है। Athena हर कॉलर की जाँच करता है।</em>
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
  <a href="#यह-कैसे-काम-करता-है"><img alt="Athena मुख्य विशेषताएँ" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## परिचय

Athena एक लोकल-फर्स्ट CLI और MCP सर्वर है जो मेन ब्रांच में जाने से पहले ही ब्रेकिंग API बदलावों को पकड़ लेता है। यह हर प्रभावित कॉलर को मैप करता है, जहाँ बदलाव स्पष्ट हो वहाँ सुरक्षित डिटरमिनिस्टिक फिक्स लागू करता है, और आपके असली कंपाइलर व टेस्ट सूट से परिणाम की पुष्टि करता है। जिन सिमेंटिक बदलावों को स्टैटिक नियम हल नहीं कर सकते, उनके लिए Athena सीमित सैंडबॉक्स संदर्भ AI मॉडल को देता है और सत्यापन विफल होने पर हर बाइट को ठीक पहले जैसा रोलबैक कर देता है।

सब कुछ आपके अपने कंप्यूटर पर चलता है। कोई क्लाउड अपलोड नहीं और कोई वेक्टर डेटाबेस नहीं।

**मुख्य क्षमताएँ**

- **14 भाषाओं में ब्रेकिंग-चेंज डिटेक्शन**: Python `ast` और Tree-sitter के साथ पूरा कॉलर ब्लास्ट रेडियस।
- **प्रभावित टेस्ट चयन**: बदले गए सिंबल और उनके कॉलर्स के आधार पर रैंक किए गए टेस्ट।
- **डिटरमिनिस्टिक फिक्स**: सुरक्षित मैकेनिकल रिफैक्टर (रीनेम, कीवर्ड बदलाव, आर्ग्युमेंट स्वैप, `None` गार्ड, डॉकस्ट्रिंग सिंक), रियल-वर्ल्ड रीप्ले में शून्य गलत बदलाव।
- **AI-सहायता प्राप्त रिपेयर**: लोकल Ollama मॉडल, किसी भी OpenAI-कम्पैटिबल HTTP एंडपॉइंट, या बिना API की वाले MCP `handoff` के साथ।
- **फेल-क्लोज़्ड सत्यापन**: तभी पास दिखाता है जब कंपाइलर और टेस्ट वास्तव में चले और पास हुए हों।
- **बिट-सटीक रोलबैक**: लाइन एंडिंग, BOM और अन्य अनकमिटेड बदलावों को सुरक्षित रखता है।

## विषय-सूची

- [इंस्टॉलेशन](#इंस्टॉलेशन)
- [त्वरित शुरुआत](#त्वरित-शुरुआत)
- [यह कैसे काम करता है](#यह-कैसे-काम-करता-है)
- [AI-सहायता प्राप्त रिपेयर](#ai-सहायता-प्राप्त-रिपेयर)
- [MCP और CI इंटीग्रेशन](#mcp-और-ci-इंटीग्रेशन)
- [बेंचमार्क](#बेंचमार्क)
- [दस्तावेज़](#दस्तावेज़)
- [Star हिस्ट्री](#star-हिस्ट्री)
- [लाइसेंस](#लाइसेंस)

## इंस्टॉलेशन

Python 3.13 या नया संस्करण और Git आवश्यक है।

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

`[ast]` एक्स्ट्रा सभी 14 भाषाओं के लिए Tree-sitter ग्रामर इंस्टॉल करता है। हल्के इंस्टॉल के लिए `pip install -e .` चलाएँ। अपना एनवायरनमेंट जाँचने के लिए `athena doctor .` चलाएँ।

## त्वरित शुरुआत

```bash
# रिपॉज़िटरी मैप करें और कोड ग्राफ़ क्वेरी करें
athena map .
athena graph . --query "auth"

# ब्रेकिंग बदलाव और प्रभावित कॉलर्स खोजें
athena check --staged
athena breaking-changes . --base main --target HEAD

# डिटरमिनिस्टिक फिक्स का प्रीव्यू देखें और प्रभावित टेस्ट चुनें
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# कंपाइलर, टाइप चेकर और प्रभावित टेस्ट से सत्यापित करें
athena verify-fix . --base main --target WORKING_TREE
```

## यह कैसे काम करता है

```mermaid
flowchart LR
    Map["मैप और ग्राफ़"] --> Detect["ब्रेकिंग बदलाव खोजें"]
    Detect --> Fix["फिक्स या AI रिपेयर"]
    Fix --> Verify["सत्यापन या रोलबैक"]
```

1. **मैप।** `athena map` और `athena graph` एक्सपोर्ट्स और कॉल साइट्स को `.athena/graph.json` में इंडेक्स करते हैं।
2. **डिटेक्ट।** `athena breaking-changes` हटाए गए सिंबल, नए अनिवार्य पैरामीटर और आर्ग्युमेंट बदलाव पकड़ता है, जिसमें हटाए गए Python सिंबल के पुराने इम्पोर्ट और YAML/Jinja टेम्पलेट रेफरेंस (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`) भी शामिल हैं।
3. **फिक्स।** `athena fix` केवल प्रमाणित रूप से सुरक्षित पैच ही लागू करता है। सिग्नेचर बदलने वाले रीनेम रिव्यू के लिए भेजे जाते हैं, और यदि मैकेनिकल पैच सत्यापन में विफल हो तो Athena रोलबैक करके टास्क AI को सौंपता है।
4. **वेरिफाई।** `athena verify-fix` असली टूलचेन (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) चलाता है और बिना टेस्ट या अधूरी टूलचेन पर कभी झूठा ग्रीन चेक नहीं देता।

**समर्थित भाषाएँ:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby, और Scala।

| कमांड | उद्देश्य |
| :--- | :--- |
| `athena map` / `athena graph` | आर्किटेक्चर अवलोकन और कोड ग्राफ़ क्वेरी |
| `athena breaking-changes` | कॉलर ब्लास्ट रेडियस के साथ AST डिफ़ ऑडिट |
| `athena affected-tests` | रैंक किए गए प्रभावित टेस्ट का चयन |
| `athena fix` | सुरक्षित डिटरमिनिस्टिक पैच का प्रीव्यू या लागू करना |
| `athena repair` | रोलबैक के साथ क्लोज़्ड-लूप डिटरमिनिस्टिक और AI रिपेयर |
| `athena verify-fix` | कंपाइलर, टाइप चेकर, टेस्ट और AST री-ऑडिट |
| `athena check` / `athena semver-check` | प्री-कमिट और CI रिलीज़ गेट्स (JSON, SARIF, HTML) |
| `athena doctor` | एनवायरनमेंट और टूलचेन डायग्नोस्टिक्स |

सभी 21 सबकमांड का पूरा विवरण [docs/cli-examples.md](../../docs/cli-examples.md) में है।

## AI-सहायता प्राप्त रिपेयर

```bash
# किसी भी सक्रिय MCP क्लाइंट को सुरक्षित संदर्भ दें (कोई अतिरिक्त API की नहीं)
athena repair . --base main --target WORKING_TREE --provider handoff

# Ollama के ज़रिए कोई भी लोकल मॉडल
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply

# कोई भी OpenAI-कम्पैटिबल HTTP एंडपॉइंट
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

लाइव-वेरिफ़ाइड प्रोवाइडर: `handoff`, `ollama`, और `openai-compat`। Athena किसी विशेष मॉडल को बाध्य नहीं करता। प्रयोगात्मक CLI एडेप्टर की लाइव जाँच के लिए [CONTRIBUTING.md](../../CONTRIBUTING.md) देखें।

## MCP और CI इंटीग्रेशन

Athena `stdio` या लोकल लूपबैक HTTP पर 18 MCP टूल्स, 6 रिसोर्स और 4 वर्कफ़्लो प्रॉम्प्ट प्रदान करता है।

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

अधिक जानकारी के लिए [docs/integrations.md](../../docs/integrations.md) देखें।

## बेंचमार्क

सभी परिणाम वास्तविक ओपन-सोर्स कमिट इतिहास पर मापे गए हैं।

**डिटरमिनिस्टिक कोर (बिना AI)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Athena डिटरमिनिस्टिक कोर बेंचमार्क" width="100%" />
</p>

**AI-सहायता प्राप्त रिपेयर (टेस्टिंग में प्रयुक्त संदर्भ मॉडल)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Athena AI रिपेयर बेंचमार्क" width="100%" />
</p>

## दस्तावेज़

- [CLI संदर्भ](../../docs/cli-examples.md)
- [मूल्यांकन और कार्यप्रणाली](../../docs/evaluation.md)
- [इंटीग्रेशन: CI, Docker, MCP, AI प्रोवाइडर](../../docs/integrations.md)
- [चेंजलॉग](../../CHANGELOG.md)
- [सुरक्षा नीति](../../SECURITY.md)
- [योगदान गाइड](../../CONTRIBUTING.md)

## Star हिस्ट्री

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## लाइसेंस

[Apache 2.0 लाइसेंस](../../LICENSE) के अंतर्गत जारी। रखरखाव: Aaryan Rawat।

# 🌿 Green ICT Analyzer

Estimates how much electricity and CO₂ a college can save by switching off WiFi routers, using sleep mode on lab computers and choosing efficient networks. Environmental Studies Project No. 60.

**Live website: https://green-ict-analyzer.streamlit.app**

(If it says the app is asleep, press the button to wake it up and wait a moment.)

## What it does

- Calculates energy and carbon, before and after, for WiFi, mobile data and the computer lab
- Reads your values and your plan from a **CSV or Word file** (.csv, .docx, .doc), works out the values your plan leaves open, and fills the form
- Works in **English, Hindi, Nepali, Bengali, Spanish and French**

The file reader uses rules, not an AI model, so it needs no API key. Check the table it shows before you use the values.

## Run it on your computer

```
pip install -r requirements.txt
streamlit run app.py
```

## Files

| File | What is in it |
|---|---|
| `app.py` | The page |
| `energy.py` | Energy formulas, and the rules that work out suited values |
| `file_reader.py` | Opens CSV and Word files |
| `value_finder.py` | Finds the values in the text of a file |
| `i18n.py`, `locales/` | Languages. To add one, copy `locales/en.json` and translate it |

Based on the team project [ANAYA365/green-ict-analyzer](https://github.com/ANAYA365/green-ict-analyzer).

# IP-SAKTI Sahayak

An assistant for Ayurveda innovators. It answers questions on patents, biodiversity approvals, licensing,
advertising and export rules, and shows the source of every point. Indian and international rules are kept apart.

Information only, not legal advice.

## Run it

You need Python 3.11 or newer and Node 20 or newer. Use two terminals.

**1. Backend**

```
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Mac or Linux
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Check: http://127.0.0.1:8000/api/health should show `"status": "healthy"`.

**2. Frontend**

```
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

**Translation (optional).** Copy `backend/.env.example` to `backend/.env` and add your Bhashini keys. Without keys the
app shows answers in English and says so. Never commit `.env`.

## Test it

```
cd backend
python -m pytest
```

`tests/questions.json` holds the question set: what must be cited, what must be refused, and what needs more details.
Add a line there whenever you find a wrong answer.

Try these on screen:

| Ask | Expected |
| --- | --- |
| Can I patent classical Triphala Churna from Sharangadhara Samhita? | Very unlikely, with Section 3(p) |
| Which NBA form does an Indian startup file for a herbal patent? | Form 8, then Form 9 |
| Can I advertise that my churna cures diabetes? | Do not advertise this, with the 1954 Act |
| What is the capital of France? | Refused |
| Which herb is best for diabetes? | Refused: no medical advice |
| What does Section 3(z) say? | Can't confirm it |

## How it works

```
question -> scope check -> product type -> jurisdiction -> specialists -> answer with sources
                 |              |
              refusal     asks for details
```

- `backend/corpus/`: the law files, one `##` section per rule. These are our summaries, not the official text.
- `backend/app/agents/scope.py`: decides what can be answered.
- `backend/app/agents/specialists.py`: the prepared findings and their sources.
- `backend/app/rag/`: loads the law files and searches them.

### Correct or add a law

Edit the file in `backend/corpus/`, set its `status` (`in_force`, `replaced` or `not_in_force`), `last_checked` date and
`source_url`, then restart the backend and run the tests. No index has to be rebuilt.

## Current limits

- No language model yet. The answers are prepared sentences chosen by rules, so unusual wording can be misunderstood.
- Search is by keyword. Multilingual vector search is planned for Phase 2.
- Not covered yet: trade marks, GI, designs, copyright, plant varieties, manufacturing quality rules, and the product
  rules of countries other than the US.
- Rules without a `last_checked` date have not been rechecked against an official source. The app shows this.
- No patent agent has reviewed the content.

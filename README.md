# Atithi

Wedding room and vehicle planner built for Winter Hacks (WeMakeDevs x AWS Builder Center), December 2026.

## What it does

One coordinator manages rooms, vehicles, and event trips for all wedding guests. When something changes — a late train, extra guests, a broken car — the app re-plans and shows a before/after diff. Nothing changes until the coordinator approves.

## Stack

- Backend: Python on AWS Lambda
- API: AWS API Gateway
- Database: AWS DynamoDB
- Frontend: AWS Amplify
- AI agent: Strands Agents

## Setup

```bash
git clone https://github.com/Preet-Kotak/Atithi.git
cd Atithi
python -m venv .venv
.venv\Scripts\activate
pip install boto3 "botocore[crt]" pytest strands-agents
```

Connect to AWS:

```bash
aws login --region ap-southeast-2
aws configure set region ap-southeast-2
aws sts get-caller-identity
```

Run tests:

```bash
python -m pytest
```

## AI tools used

- Claude (Anthropic) — project planning, starter code
- Kiro (AWS) — development assistance ([@Preet-Kotak](https://github.com/Preet-Kotak))
- Codex (OpenAI) — development assistance ([@Sai01tailor](https://github.com/Sai01tailor))
- Kiro (AWS) — development assistance ([@Krish-9441](https://github.com/Krish-9441))

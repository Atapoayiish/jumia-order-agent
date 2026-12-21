# Phase 5 - Cost and Security Review

## Cost review

Architecture is serverless pay per use, no always-on server.

| Service | Pricing model | Demo cost driver |
|---|---|---|
| S3 frontend | Storage + requests | index.html only, cents |
| API Gateway HTTP API | Per million requests | Chat requests only |
| Lambda | Requests + GB-seconds, 512 MB, 60s timeout | Gemini wait time is main duration |
| DynamoDB on-demand | Per read/write request | Order lookup and reschedule |
| SSM Parameter Store | Standard parameter | Gemini key fetch cached in warm Lambda |
| Gemini API | Per token, free tier in demo | Main variable cost at scale |
| CloudWatch Logs | Ingestion + storage | Lambda logs, set retention in production |

Cost controls already in place:
- API Gateway throttling 5 req/sec rate, 10 burst
- Message max 500 characters, history last 10
- Guardrail blocks before Gemini call
- Lambda memory 512 MB, timeout 60s
- No NAT Gateway, no EC2, no RDS idle cost
- DynamoDB on-demand, no provisioned capacity idle cost

Production next cost steps: CloudWatch log retention, AWS Budgets alarm, Gemini token usage logging, cache policy embeddings, reserved concurrency limit on Lambda.

## Security review

Controls in place:
- Gemini key in SSM Parameter Store, not in GitHub, not in Terraform, fetched with decryption
- Lambda IAM least privilege: DynamoDB orders/memory Get/Update/Put, SSM GetParameter only that parameter, CloudWatch Logs
- Private S3 bucket for lambda.zip code, public S3 only for frontend index.html
- CORS tightened to frontend origin only
- API throttling against abuse
- Input validation: message length, order ID format JM-12345, reschedule date allowlist
- Prompt injection phrase blocking before model call
- Internal errors hidden from customer
- .gitignore blocks .env, *.db, *.tfstate, build/, *.zip

Known limitations, honest production gaps:
- No authentication yet, anyone with API URL can call chat. Production: Cognito or API key plus WAF.
- CORS is browser control, not authentication. Direct curl bypasses CORS.
- Prompt injection blocklist is basic, production: Bedrock Guardrails or dedicated classifier, output filtering.
- S3 website is HTTP, production: CloudFront with HTTPS and custom domain.
- No WAF, production: AWS WAF rate rule and managed rules on API Gateway or CloudFront.
- Order ownership not verified, customer could query another order ID. Production: authenticated user linked to orders.
- CloudWatch log retention and alarms not set yet.

## Evals

Run:
```powershell
python evals/run_evals.py
```

Result: 8/8 passed. Cases cover order status, delivered order, unknown order, returns policy RAG, prompt injection blocked, api key blocked, empty blocked, long message blocked.

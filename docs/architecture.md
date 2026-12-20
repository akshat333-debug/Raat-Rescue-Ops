# Architecture

Everything runs in AWS region **ap-southeast-2**, pay-per-request only, deployed from `backend/template.yaml` (AWS SAM).

```mermaid
flowchart LR
  subgraph People
    SP[Spotter<br/>phone, no login]
    CR[Van crew]
    CT[Shelter caretaker]
    CO[Coordinator]
  end

  WEB[React + Vite web app<br/>MapLibre + Amazon Location tiles]
  COG[Amazon Cognito<br/>groups: crew, caretaker, coordinator]
  API[API Gateway HTTP API<br/>JWT authorizer, throttled]

  SP --> WEB
  CR & CT & CO --> WEB
  WEB -- sign in --> COG
  WEB --> API

  subgraph Lambdas[AWS Lambda, Python 3.12]
    AF[ApiFunction<br/>cases, claim, state machine,<br/>destination, route, audio]
    EF[EnrichFunction]
    RF[RecheckFunction]
    CF[CoordinatorFunction<br/>agent + morning report]
    SF[SheltersFunction]
  end

  API --> AF
  API -- coordinator only --> CF

  S3[(Amazon S3<br/>cases, events, shelters,<br/>photos, voice notes, reports<br/>conditional writes)]
  AF <--> S3
  AF -- async invoke --> EF
  EF --> TR[Amazon Transcribe<br/>hi-IN]
  EF --> BR[Amazon Bedrock<br/>GLM-5 intake, gpt-oss-120b agent<br/>via Strands Agents]
  EF --> OM[Open-Meteo forecast]
  EF --> S3
  AF --> LOC[Amazon Location<br/>geocode, route matrix]
  AF --> POL[Amazon Polly<br/>Kajal, Hindi]
  AF -- refusal below 10°C --> SCH[EventBridge Scheduler<br/>one-time re-check, +2 h]
  SCH --> RF --> S3
  CF --> BR
  CF <--> S3
  CRON1[EventBridge cron<br/>06:00 IST] --> CF
  CRON2[EventBridge cron<br/>daily] --> SF
  SF -- public DUSIB occupancy page --> S3
```

## Who decides what (D-18)
| Step | Decided by |
|---|---|
| Fields from a voice note or text (count, gender, age, flags, landmark) | LLM (Bedrock), output validated |
| Priority, destination shelter and backup, pickup order, re-check time | Plain code (`backend/shared/rules.py`) |
| Every state change | Plain code: conditional S3 write against the state machine (`backend/shared/store.py`), logged with who and when |
| Which free van to send to which waiting case | Plain code (`ops.van_pairs`: most urgent, then longest waiting); the assistant only says it |
| Coordinator suggestions | LLM proposes; code drops illegal ones; a human clicks Confirm |
| Morning report numbers | Plain code (`backend/shared/ops.py`); the LLM only writes sentences around them |

## Case states
```mermaid
stateDiagram-v2
  [*] --> reported
  reported --> triaged: enrichment
  triaged --> claimed: crew claims (one crew only)
  claimed --> en_route
  en_route --> picked_up
  picked_up --> delivered: caretaker confirms
  picked_up --> denied_at_shelter: can't take
  denied_at_shelter --> rerouted: backup picked by rules
  rerouted --> delivered
  rerouted --> denied_at_shelter
  claimed --> refused
  en_route --> refused
  refused --> recheck_scheduled: min below 10°C
  recheck_scheduled --> triaged: Scheduler, 2 h later
  claimed --> triaged: coordinator releases
  en_route --> triaged: coordinator releases
  reported --> duplicate
  triaged --> duplicate
  delivered --> [*]
```
`cancelled` is reachable from every open state except `picked_up` and `rerouted` (someone is in the van).

## Why these choices
- **S3 instead of DynamoDB:** an organisation policy on our account blocks creating DynamoDB tables; S3 `If-Match` / `If-None-Match` gives the same "only one crew can claim" guarantee (D-25).
- **Live updates through AppSync (D-72):** each case write pings topic `board` and sha256(case id); screens refetch through the normal API. Pings carry no data, only Lambdas (IAM) may publish, and a 10 s poll stays as the fallback.
- **Region ap-southeast-2:** the only region our account can use.

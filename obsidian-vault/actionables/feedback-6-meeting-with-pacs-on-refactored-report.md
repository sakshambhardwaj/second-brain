---
type: voice-memo-feedback
memo_id: 6
source: "[[sources/voice-memo-20260605-160136-6-meeting-with-pacs-on-refactored-report.md]]"
generated: 2026-06-05T09:55:04+00:00
---

# Feedback: Meeting with PACS on refactored Report

## Summary
The team is discussing changes to the report generation architecture for Prudential, involving additional services and potential hosting on their site versus 360F's environment. They aim to ensure Murli (Moldi) understands these changes before deploying the refactored reports in September.

## Notes
- The current setup involves a report engine hosted within the Prudential environment but calling an API from 360F for templates.
- Deploying additional services like orchestration and transformer on Prudential will change how updates are managed.
- There's uncertainty about whether Prudential should host all services or have 360F do it, which affects maintenance requirements.
- The team needs to finalize the deployment strategy with Murli (Moldi) before making any production changes.

## Actionables
- [ ] Confirm Kader’s availability for Monday rescheduling of the meeting with Murli
- [ ] Prepare a document outlining the new steps needed for deploying refactored reports on Prudential
- [ ] Schedule a call with Murli (Moldi) to discuss technical details and deployment strategy

## Memory facts
- The report engine currently runs within the Prudential environment but fetches templates from 360F.
- Deploying services like orchestration and transformer on Prudential will require new deployment steps.
- Hosting all services on 360F’s site would avoid maintenance issues for Prudential, but involves PI data leaving Prudential's environment.

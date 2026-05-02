# BFSI Policy Documents

Place PDF files here before running ingestion.

## Recommended documents

Policy Q&A tab:
- arogya_sanjeevani.pdf (download from IRDAI — see project README)
- sbi_superhealth.pdf

Claims tab:
- sbi_group_health.pdf

Fraud / regulatory:
- irdai_tpa_regulations.pdf

## Ingest command
cd backend
python ingest.py docs/arogya_sanjeevani.pdf

## Verify ingestion
python ingest.py docs/  (ingests everything in this folder)

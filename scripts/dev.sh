#!/bin/bash
docker compose up -d postgres redis
cd apps/api && uvicorn app.main:app --reload --port 8000 &
cd apps/web && npm run dev

# Repository Guidelines

## Project Structure & Module Organization
`backend/` hosts the FastAPI service: keep routes in `backend/routers/`, ORM models in `backend/models/`, and business logic in `backend/services/`. `frontend/` is the Vue 3 + Vite app, with pages in `frontend/src/views/`, API wrappers in `frontend/src/api/`, and router setup in `frontend/src/router/`. Training and inference entry points are `train.py` and `infer.py`. Helper scripts live in `scripts/`. Treat `runs/`, `backend/uploads/`, `backend/results/`, and `video/` as generated artifacts. `ultralytics/` is vendored upstream code, so keep changes there minimal and documented.

## Build, Test, and Development Commands
Install dependencies with `pip install -r backend/requirements.txt` and `cd frontend && npm install`. Initialize MySQL tables with `python scripts/init_db.py`. Run the full stack via `bash scripts/start_all.sh`, or start services separately with `cd backend && uvicorn main:app --reload` and `cd frontend && npm run dev -- --host 0.0.0.0`. Build the frontend with `cd frontend && npm run build`. Typical model commands are `python train.py --model yolo26n.pt --epochs 100` and `python infer.py --model runs/yolo26n_exp/weights/best.pt --source ./video`.

## Coding Style & Naming Conventions
Follow the existing code style. Python uses 4-space indentation, `snake_case`, and thin routers that defer logic to `services/`. Vue and JavaScript use 2-space indentation, no semicolons, PascalCase for views/components such as `Dashboard.vue`, and camelCase for multiword API modules such as `feedSupply.js`. Prefer extending an existing domain module over adding cross-layer helpers.

## Testing Guidelines
There is no dedicated app test suite yet, so every change needs a targeted verification step. For backend or UI work, run the affected service and exercise one real API or page flow. For model or dataset changes, use focused validation such as `python train.py --mode val --model runs/.../best.pt` or `python infer.py --source ...`. If you touch `ultralytics/`, run the smallest relevant `pytest ultralytics/tests/test_*.py` target.

## Commit & Pull Request Guidelines
Recent history uses short, imperative subjects such as `update README`, sometimes with concise Chinese context. Keep messages brief and specific, for example `backend: validate upload size`. Pull requests should describe the behavior change, note config or data impacts, list commands run, and include screenshots for UI updates. Link related issues or datasets when training or inference outputs are affected.

## Security & Configuration Tips
Runtime settings are defined in `backend/config.py`. Override `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and `SECRET_KEY` with environment variables instead of committing local secrets. Do not commit large weights, uploaded videos, or result files unless they are intentional fixtures.

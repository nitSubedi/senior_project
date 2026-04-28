# Glycosylation Site Predictor

A deep learning-based web application for predicting N-linked and O-linked glycosylation sites in protein sequences.

## Project Structure

```
glyco-predictor/
├── frontend/          # React + TypeScript web interface
├── backend/           # FastAPI REST API
├── ml/                # Machine learning training pipeline
│   ├── data/          # Data download and preprocessing
│   ├── models/        # Model architecture definitions
│   ├── training/      # Training and evaluation scripts
│   └── notebooks/     # Jupyter notebooks for exploration
├── docker-compose.yml # Container orchestration
└── README.md
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.11+ (for ML training)
- Node.js 20+ (for frontend development)

### Running with Docker

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

The application will be available at:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

### Local Development

#### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows
pip install -r requirements.txt

# Start PostgreSQL (or use Docker)
docker-compose up -d db

# Run the server
uvicorn app.main:app --reload
```

#### Frontend

```bash
cd frontend
npm install
npm run dev
```

#### ML Training

```bash
cd ml
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Download training data
python data/download_uniprot.py --output data/splits

# Train the model
python training/train.py --config training/config.yaml

# Evaluate
python training/evaluate.py --model best_model.pt --test data/splits/test.csv
```

## Model Architecture

The predictor uses:
1. **ESM-2** (650M parameters) for protein sequence embeddings
2. **Classification head** for per-residue glycosylation prediction

Classes:
- 0: No glycosylation site
- 1: N-linked glycosylation (N-X-S/T motif)
- 2: O-linked glycosylation (S/T residues)

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/predict` | POST | Predict glycosylation sites for a sequence |
| `/api/protein/{uniprot_id}` | GET | Fetch protein info from UniProt |
| `/api/predictions/{id}` | GET | Retrieve saved prediction |
| `/health` | GET | Health check |

## Data Sources

- **UniProt**: Primary source for protein sequences and glycosylation annotations
- **GlyGen**: Additional glycosylation site data
- **GlyConnect**: Glycan structure information

## License

MIT License - See LICENSE file for details.

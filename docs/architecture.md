# TeleBot Architecture

## System Overview
TeleBot follows a modern web application architecture with a React frontend and FastAPI backend.

## Technology Stack
- **Frontend**: React + Vite + Tailwind CSS
- **Backend**: FastAPI (Python)
- **Database**: SQLite
- **API**: RESTful API

## Architecture Layers

### Frontend Layer
- React-based SPA
- Vite for build tooling
- Tailwind CSS for styling
- Component-based architecture

### Backend Layer
- FastAPI application
- Modular structure:
  - routes: API endpoints
  - services: Business logic
  - models: Database models
  - schemas: Pydantic schemas
  - db: Database configuration

### Data Layer
- SQLite database
- SQLAlchemy ORM
- Migrations support

## Project Structure
```
TELEBOT/
├── frontend/          # React application
├── backend/           # FastAPI application
│   └── app/
│       ├── routes/    # API endpoints
│       ├── services/  # Business logic
│       ├── models/    # Database models
│       ├── schemas/   # Pydantic schemas
│       └── db/        # Database configuration
├── database/          # SQLite database files
├── docs/              # Documentation
└── README.md
```

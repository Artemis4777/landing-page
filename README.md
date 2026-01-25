# Personal Landing Page

This repository contains a full‑stack personal landing page consisting of a modern React‑based frontend and a lightweight Python API backend. The primary goal of the project is to demonstrate sound architectural judgment, clean system boundaries, and familiarity with contemporary web deployment patterns—without unnecessary complexity.

---

## High‑Level Architecture

```
Browser
  └─ Next.js Frontend (Vercel)
        └─ HTTPS requests
              └─ API Gateway (HTTP API)
                    └─ AWS Lambda (Container Image)
                          └─ FastAPI application
```

The system is intentionally split into two independently deployable components:

- **Frontend:** A statically optimized Next.js application responsible solely for presentation.
- **Backend:** A stateless FastAPI service deployed to AWS Lambda using a container image, responsible for serving structured content.

This separation mirrors real‑world production systems while remaining appropriate in scope for a personal project.

---

## Frontend

### Technology

- **Next.js (App Router)**
- **TypeScript**
- **Tailwind CSS**
- **shadcn/ui (select components only)**

### Responsibilities

- Render the landing page UI
- Fetch data from the backend API
- Provide SEO‑friendly, fast initial page loads

The frontend is deployed on **Vercel**, which provides:

- GitHub‑based CI/CD
- Automatic static optimization
- Edge‑optimized global delivery

All backend communication is performed via HTTPS using an environment‑configured API base URL.

### UI Component Strategy (shadcn/ui)

The frontend uses **shadcn/ui** selectively as a source of composable, accessible UI primitives rather than as a full design system.

Key principles guiding its use:

- **Ownership over abstraction:** Components are copied into the codebase and fully owned, avoiding dependency lock‑in
- **Minimal surface area:** Only layout‑level components (e.g., cards, separators, buttons) are used
- **Content‑first design:** Visual structure supports content clarity rather than visual novelty

This approach provides strong defaults and accessibility guarantees while keeping the UI intentionally simple and easy to reason about.

---

## Backend

### Technology

- **Python 3.11**
- **FastAPI**
- **Mangum (ASGI → AWS Lambda adapter)**
- **Docker container image**

### Responsibilities

- Expose read‑only API endpoints (e.g., profile, projects, links)
- Validate and serialize responses using explicit schemas
- Remain stateless and side‑effect free

The backend is deployed as a **container image to AWS Lambda**, fronted by **API Gateway (HTTP API)**.

### Why FastAPI

FastAPI was chosen over more minimal frameworks (e.g., Flask) because it:

- Enforces explicit request/response schemas
- Integrates naturally with Python type hints
- Generates OpenAPI documentation automatically
- Is well‑suited to API‑only services

### Why Lambda with Containers

AWS Lambda container images provide:

- No server management
- Pay‑per‑request cost model
- Automatic scaling to zero
- A consistent, Docker‑based build process

The application does **not** run a long‑lived web server (e.g., `uvicorn`). Instead, API Gateway invokes the Lambda handler, which routes requests through FastAPI using Mangum.

---

## Repository Structure

```
/
├─ frontend/        # Next.js application
├─ backend/         # FastAPI application
│   ├─ app/
│   ├─ Dockerfile   # Lambda‑compatible container image
│   └─ requirements.txt
└─ README.md
```

This monorepo structure simplifies coordination between frontend and backend while keeping clear boundaries between concerns.

---

## Design Principles

Several deliberate constraints guide this project:

- **Stateless backend:** No database or persistence layer
- **Read‑only API:** No authentication or mutations (for now)
- **Clarity over cleverness:** Every component should be easy to explain

These decisions keep the project focused and extensible without overengineering.

---

## Future Extensions (Out of Scope for Initial Version)

Possible follow‑ups include:

- Contact form with email delivery
- CMS‑backed or file‑based blog content
- Authentication and protected endpoints
- Infrastructure as Code (e.g., Terraform)
- Observability (logging, tracing)

These are intentionally deferred to preserve scope discipline.

---

## Summary

This project is designed to demonstrate:

- Clean frontend/backend separation
- Practical use of AWS serverless infrastructure
- Modern React and Python tooling
- Thoughtful tradeoff analysis

It favors explicitness, maintainability, and real‑world patterns over novelty or unnecessary complexity.


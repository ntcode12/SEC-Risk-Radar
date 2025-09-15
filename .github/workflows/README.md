# GitHub Actions Workflows

This directory contains all the CI/CD workflows for the 10-K Risk Radar project.

## Workflows Overview

| Workflow | File | Purpose | Triggers |
|----------|------|---------|----------|
| **Terraform CI/CD** | `terraform-ci.yml` | Infrastructure validation and deployment | Push/PR on terraform files |
| **API CI/CD** | `api-ci.yml` | FastAPI testing and deployment | Push/PR on API files |
| **Lambda CI/CD** | `lambda-ci.yml` | Lambda functions testing and deployment | Push/PR on Lambda files |
| **Security Scanning** | `security.yml` | Comprehensive security checks | Push/PR + daily schedule |
| **Code Quality** | `quality.yml` | Linting, formatting, and coverage | Push/PR |
| **Production Deployment** | `deploy-production.yml` | Release-based production deployment | Release published |

## Workflow Status Badges

Add these to your main README.md:

```markdown
[![Terraform CI/CD](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/terraform-ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/terraform-ci.yml)
[![API CI/CD](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/api-ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/api-ci.yml)
[![Security Scanning](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/security.yml/badge.svg)](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/security.yml)
[![Code Quality](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/quality.yml/badge.svg)](https://github.com/YOUR_USERNAME/integration_project/actions/workflows/quality.yml)
```

## Quick Start

1. **Set up GitHub Secrets** (see `docs/CI-CD-SETUP.md`)
2. **Configure branch protection rules**
3. **Install pre-commit hooks locally**:
   ```bash
   pip install pre-commit
   pre-commit install
   ```

## Development Workflow

1. Create feature branch from `develop`
2. Make changes and commit (pre-commit hooks will run)
3. Push branch and create PR to `main`
4. CI workflows will run automatically
5. Review and merge after all checks pass
6. Main branch deployment happens automatically

## Production Deployment

1. Create a GitHub release
2. Production deployment workflow triggers
3. Smoke tests verify deployment
4. Monitor application health

For detailed setup and troubleshooting, see `docs/CI-CD-SETUP.md`.
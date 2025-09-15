# CI/CD Setup Guide

This document outlines the comprehensive CI/CD pipeline setup for the 10-K Risk Radar project using GitHub Actions.

## Overview

The CI/CD pipeline consists of several workflows:

1. **Terraform CI/CD** - Infrastructure validation and deployment
2. **API CI/CD** - FastAPI application testing and deployment
3. **Lambda CI/CD** - Lambda functions testing and deployment
4. **Security Scanning** - Comprehensive security checks
5. **Code Quality** - Linting, formatting, and coverage
6. **Production Deployment** - Release-based production deployments

## Required GitHub Secrets

### AWS Credentials
- `AWS_ACCESS_KEY_ID` - AWS access key for deployment
- `AWS_SECRET_ACCESS_KEY` - AWS secret key for deployment

### Application Secrets
- `DB_PASSWORD` - Database password for development environment
- `PROD_DB_PASSWORD` - Database password for production environment
- `OPENAI_API_KEY` - OpenAI API key for embeddings
- `SEC_API_KEY` - SEC API key for data ingestion

### GitHub Token (automatically provided)
- `GITHUB_TOKEN` - Automatically provided by GitHub Actions

## Setting Up GitHub Secrets

1. Go to your repository settings
2. Navigate to "Secrets and variables" → "Actions"
3. Click "New repository secret"
4. Add each secret listed above

## Workflow Triggers

### Terraform CI/CD (`terraform-ci.yml`)
- **Triggers**: Push to main/develop, PR to main (for terraform files)
- **Validation**: Format check, security scan, validation
- **Planning**: Shows plan on PRs
- **Deployment**: Auto-deploys on push to main

### API CI/CD (`api-ci.yml`)
- **Triggers**: Push to main/develop, PR to main (for API files)
- **Testing**: Unit tests, integration tests, coverage
- **Quality**: Linting, type checking, security scanning
- **Deployment**: Docker build and EC2 deployment

### Lambda CI/CD (`lambda-ci.yml`)
- **Triggers**: Push to main/develop, PR to main (for Lambda files)
- **Testing**: Individual function testing
- **Packaging**: ZIP file creation
- **Deployment**: Direct Lambda function updates

### Security Scanning (`security.yml`)
- **Triggers**: Push, PR, daily schedule
- **Scans**: Secrets, dependencies, infrastructure, containers
- **Reporting**: SARIF uploads to GitHub Security

### Code Quality (`quality.yml`)
- **Triggers**: Push, PR
- **Checks**: Black, isort, flake8, mypy, pylint
- **Coverage**: Test coverage reporting
- **Documentation**: API spec generation

### Production Deployment (`deploy-production.yml`)
- **Triggers**: Release published
- **Deployment**: Full production infrastructure and application
- **Testing**: Smoke tests and health checks

## Environments

### Development
- Automatic deployment on push to `main`
- Full testing suite
- Security scanning

### Production
- Manual deployment via GitHub releases
- Requires approval (configure in repository settings)
- Comprehensive smoke tests

## Branch Protection Rules

Recommended branch protection rules for `main`:

1. Require pull request reviews before merging
2. Require status checks to pass before merging:
   - Terraform Validate
   - Test API
   - Test Lambda Functions
   - Lint and Format Check
   - Security Scanning
3. Require branches to be up to date before merging
4. Require conversation resolution before merging

## Local Development Setup

### Install Pre-commit Hooks
```bash
pip install pre-commit
pre-commit install
```

### Manual Quality Checks
```bash
# Format code
black api/ scripts/ tests/
isort api/ scripts/ tests/

# Lint code
flake8 api/ scripts/ tests/
mypy api/

# Run tests
pytest tests/ -v --cov=api
```

## Monitoring and Notifications

### Failed Workflows
- GitHub will send email notifications for failed workflows
- Consider setting up Slack integration for team notifications

### Security Alerts
- Dependabot will create PRs for dependency updates
- Security scanning results appear in GitHub Security tab
- Configure notifications in repository settings

## Secrets Management Best Practices

1. **Rotate secrets regularly** - Update AWS keys and API keys periodically
2. **Use least privilege** - AWS users should have minimal required permissions
3. **Environment separation** - Use different secrets for dev/staging/prod
4. **Audit access** - Monitor who has access to repository secrets

## Troubleshooting

### Common Issues

1. **AWS Permission Errors**
   - Verify AWS credentials are correct
   - Check IAM user has necessary permissions
   - Ensure Terraform state bucket exists and is accessible

2. **Terraform State Conflicts**
   - Use Terraform workspaces for multiple environments
   - Ensure state locking is configured

3. **Docker Build Failures**
   - Check Dockerfile syntax
   - Verify all dependencies are in requirements.txt
   - Check for sufficient disk space in GitHub Actions

4. **Test Failures**
   - Ensure test database is properly configured
   - Check environment variables are set correctly
   - Verify test data and fixtures

### Debugging Workflows

1. Enable debug logging by setting repository secret:
   - `ACTIONS_STEP_DEBUG` = `true`

2. Use workflow dispatch for manual testing

3. Check workflow logs in GitHub Actions tab

## Performance Optimization

### Caching
- Python dependencies are cached between runs
- Docker layers are cached with GitHub Actions cache
- Terraform state is stored in S3 for persistence

### Parallel Execution
- Multiple jobs run in parallel where possible
- Matrix strategies for testing multiple Python versions/environments

### Resource Limits
- GitHub Actions provides 2000 minutes/month for free
- Monitor usage in repository settings

## Future Enhancements

1. **Multi-environment Support**
   - Add staging environment
   - Environment-specific configuration

2. **Advanced Testing**
   - End-to-end testing
   - Performance testing
   - Load testing

3. **Enhanced Security**
   - SAST (Static Application Security Testing)
   - DAST (Dynamic Application Security Testing)
   - License compliance scanning

4. **Monitoring Integration**
   - CloudWatch integration
   - Application performance monitoring
   - Error tracking (Sentry, etc.)

## Support

For issues with the CI/CD pipeline:
1. Check workflow logs in GitHub Actions
2. Review this documentation
3. Check AWS CloudTrail for permission issues
4. Contact repository maintainers
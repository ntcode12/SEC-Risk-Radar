# Contributing to 10-K Risk Radar

Thank you for your interest in contributing to the 10-K Risk Radar project! This document provides guidelines for contributing to this AI-powered SEC filing analysis system.

## 🚀 Getting Started

### Prerequisites
- Python 3.9+
- AWS Account with appropriate permissions
- OpenAI API key
- SEC API access
- Terraform installed

### Development Setup
```bash
# Clone the repository
git clone https://github.com/your-org/10k-risk-radar.git
cd 10k-risk-radar

# Install dependencies
make install

# Set up local environment
cp .env.example .env
# Edit .env with your API keys

# Run tests
make test
```

## 🛠️ Development Workflow

### 1. Create a Feature Branch
```bash
git checkout -b feature/your-feature-name
```

### 2. Make Your Changes
- Follow existing code style and patterns
- Add tests for new functionality
- Update documentation as needed

### 3. Test Your Changes
```bash
# Run all tests
make test

# Test infrastructure changes
make infra-plan

# Test API changes
make api-start
# Test endpoints manually
```

### 4. Submit a Pull Request
- Ensure all tests pass
- Include a clear description of changes
- Reference any related issues

## 📋 Contribution Guidelines

### Code Style
- Follow PEP 8 for Python code
- Use meaningful variable and function names
- Add docstrings for all functions and classes
- Keep functions focused and small

### Testing
- Write unit tests for new functions
- Add integration tests for new features
- Ensure all tests pass before submitting
- Aim for high test coverage

### Documentation
- Update README.md for new features
- Add API documentation for new endpoints
- Update deployment guides if infrastructure changes
- Include inline code comments for complex logic

### Security
- Never commit secrets or API keys
- Use environment variables for configuration
- Follow AWS security best practices
- Validate all user inputs

## 🔧 Project Structure

```
10k-risk-radar/
├── api/                    # FastAPI application
├── terraform/              # Infrastructure as Code
├── tests/                  # Test suite
├── database/               # Database schemas
├── web/                   # Web interface
├── requirements.txt       # Python dependencies
├── Makefile              # Development commands
└── README.md             # Project documentation
```

## 🐛 Bug Reports

When reporting bugs, please include:
- Clear description of the issue
- Steps to reproduce
- Expected vs actual behavior
- Environment details (OS, Python version, etc.)
- Error messages and logs

## 💡 Feature Requests

For feature requests, please include:
- Clear description of the proposed feature
- Use case and business value
- Implementation considerations
- Potential impact on existing features

## 🚦 Pull Request Process

1. **Fork** the repository
2. **Create** a feature branch
3. **Make** your changes
4. **Test** thoroughly
5. **Update** documentation
6. **Submit** pull request
7. **Address** review feedback

### Pull Request Checklist
- [ ] Tests pass
- [ ] Documentation updated
- [ ] Code follows style guidelines
- [ ] No secrets committed
- [ ] Change log updated (if applicable)

## 🏷️ Commit Message Guidelines

Use clear, descriptive commit messages:
```
feat: add risk topic filtering to query endpoint
fix: resolve vector search timeout issue
docs: update deployment guide for AWS regions
test: add integration tests for embedding generation
```

## 📊 Code Review Process

All submissions require review by maintainers:
- Focus on code quality and security
- Ensure tests are comprehensive
- Verify documentation is updated
- Check for potential performance issues

## 🤝 Community Guidelines

- Be respectful and inclusive
- Help others learn and grow
- Share knowledge and best practices
- Follow the project's code of conduct

## 📞 Getting Help

- **Issues**: Use GitHub issues for bugs and feature requests
- **Discussions**: Use GitHub discussions for questions
- **Security**: Email security issues privately to maintainers

## 📈 Development Priorities

Current focus areas:
1. **Performance optimization** - Vector search improvements
2. **Additional data sources** - Beyond SEC filings
3. **Advanced analytics** - Risk scoring models
4. **User interface** - Interactive dashboard
5. **API enhancements** - Additional query filters

Thank you for contributing to 10-K Risk Radar! 🚀
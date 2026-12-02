# TeleBot Development Rules

## Code Style
- Follow PEP 8 for Python code
- Follow ESLint rules for JavaScript/React
- Use meaningful variable and function names
- Write self-documenting code

## Git Workflow
- Create feature branches for new features
- Write descriptive commit messages
- Pull requests required for merging
- Keep commits atomic and focused

## Backend Rules
- Use type hints for all functions
- Validate input with Pydantic schemas
- Keep routes thin, business logic in services
- Use async/await for I/O operations

## Frontend Rules
- Use functional components with hooks
- Keep components small and focused
- Use Tailwind for styling
- Implement proper error boundaries

## Database Rules
- Use SQLAlchemy ORM
- All database changes require migrations
- Use transactions for multi-step operations
- Index frequently queried columns

## Testing Rules
- Write unit tests for business logic
- Write integration tests for API endpoints
- Aim for >80% code coverage
- Test edge cases and error conditions

## Documentation Rules
- Update docs for all API changes
- Document complex algorithms
- Keep README up to date
- Use inline comments for non-obvious code

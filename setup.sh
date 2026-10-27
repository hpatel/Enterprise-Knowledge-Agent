#!/usr/bin/env bash
# -------------------------------------------------
# Create the enterprise-knowledge-agent folder layout
# -------------------------------------------------

# Exit on any error
set -e

# Base directory (current working directory)
BASE_DIR="$(pwd)"

# ------------------------------
# 1. Create top‑level directories
# ------------------------------
mkdir -p \
  backend \
  frontend \
  infrastructure \
  scripts \
  tests/unit \
  docs \
  .github

# ------------------------------
# 2. Create configuration files
# ------------------------------
touch \
  .env.dev \
  .env.dev.example \
  .gitignore \
  AGENTS.md \
  README.md

# ------------------------------
# 3. Create package files
# ------------------------------
touch backend/package.json backend/tsconfig.json
touch frontend/package.json frontend/tsconfig.json
touch infrastructure/package.json infrastructure/tsconfig.json
touch scripts/package.json scripts/tsconfig.json
touch tests/package.json tests/tsconfig.json

# ------------------------------
# 4. Create sample source files
# ------------------------------
# src/index.ts
mkdir -p backend/src
cat > backend/src/index.ts <<'EOF'
// Entry point for the backend
console.log('Backend is running...');
EOF

# src/config/index.ts
mkdir -p backend/src/config
cat > backend/src/config/index.ts <<'EOF'
export default {
  // Application configuration will be loaded from environment variables
  port: process.env.PORT || 3000,
  env: process.env.NODE_ENV || 'development',
};
EOF

# src/services/knowledgeService.ts
mkdir -p backend/src/services
cat > backend/src/services/knowledgeService.ts <<'EOF'
export class KnowledgeService {
  // Placeholder for knowledge retrieval / processing logic
  async fetchKnowledge() {
    return { success: true };
  }
}
EOF

# src/controllers/index.ts
mkdir -p backend/src/controllers
cat > backend/src/controllers/index.ts <<'EOF'
import { Request, Response } from 'express';

export const healthCheck = (req: Request, res: Response) => {
  res.json({ status: 'ok' });
};
EOF

# src/types/index.ts
mkdir -p backend/src/types
cat > backend/src/types/index.ts <<'EOF'
export interface KnowledgeItem {
  content: string;
  title: string;
  source: string;
  author: string;
  created_at: string;
  updated_at: string;
  version: string;
  permissions: string;
  document_type: string;
  metadata: Record<string, any>;
}
EOF

# test/unit/index.test.ts
mkdir -p test/unit
cat > test/unit/index.test.ts <<'EOF'
describe('Placeholder test', () => {
  test('should pass', () => {
    expect(true).toBe(true);
  });
});
EOF

# ------------------------------
# 5. Create Docker Compose file
# ------------------------------
cat > docker-compose.yml <<'EOF'
version: '3.8'

services:
  backend:
    build: ./backend
    ports:
      - "3001:3000"
    environment:
      - NODE_ENV=development
    volumes:
      - ./backend:/app
    restart: unless-stopped

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    environment:
      - NODE_ENV=development
    volumes:
      - ./frontend:/app
    restart: unless-stopped

  infrastructure:
    build: ./infrastructure
    ports:
      - "5000:5000"
    environment:
      - NODE_ENV=development
    volumes:
      - ./infrastructure:/app
    restart: unless-stopped
EOF

# ------------------------------
# 6. Create .gitignore (basic)
# ------------------------------
cat > .gitignore <<'EOF'
# Node.js
node_modules/
dist/
build/
npm-debug.log*
yarn-debug.log*
yarn-error.log*

# Environment variables
.env
.env.local
.env.development
.env.production

# Logs
*.log

# IDE / Editor folders
.vscode/
.idea/
*.suo
*.ntvs*
*.njsproj
*.sln

# OS files
.DS_Store
Thumbs.db
EOF

echo "✅ Project structure created successfully!"
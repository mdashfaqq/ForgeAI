# Hosting Guide

## Deployment Options

### Option 1: Vercel (Frontend) + Railway (Backend) - Recommended

#### Frontend (Vercel)

1. **Install Vercel CLI**
```bash
npm install -g vercel
```

2. **Deploy Frontend**
```bash
cd frontend
vercel
```

3. **Configure Environment Variables**
- No env vars needed for frontend (API proxy configured)

4. **Update API URL**
- Edit `frontend/vite.config.ts`
- Change proxy target to your backend URL

#### Backend (Railway)

1. **Install Railway CLI**
```bash
npm install -g @railway/cli
```

2. **Login**
```bash
railway login
```

3. **Create Project**
```bash
railway init
```

4. **Configure**
- Select Python as runtime
- Set start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- Add environment variables:
  - `OLLAMA_BASE_URL` or `OPENAI_API_KEY`
  - `PYTHON_VERSION`: `3.11`

5. **Deploy**
```bash
railway up
```

6. **Get Backend URL**
- Railway will provide a URL
- Update frontend proxy to use this URL

### Option 2: Render (Both Frontend + Backend)

#### Backend (Render)

1. **Create `render.yaml`**
```yaml
services:
  - type: web
    name: forgeai-backend
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn backend.main:app --host 0.0.0.0 --port $PORT
    envVars:
      - key: PORT
        value: 8000
      - key: OPENAI_API_KEY
        sync: false
```

2. **Connect GitHub Repository**
- Go to render.com
- Click "New +"
- Select "Web Service"
- Connect your GitHub repo
- Select branch: main
- Render will auto-detect Python

3. **Configure Environment Variables**
- Add `OPENAI_API_KEY` (or configure Ollama)
- Add any other env vars from `.env`

4. **Deploy**
- Click "Create Web Service"
- Render will deploy automatically

#### Frontend (Render)

1. **Create `render.yaml` for frontend**
```yaml
services:
  - type: web
    name: forgeai-frontend
    env: node
    buildCommand: cd frontend && npm install && npm run build
    startCommand: cd frontend && npm run preview
    envVars:
      - key: VITE_API_URL
        value: https://your-backend-url.onrender.com
```

2. **Deploy**
- Create another web service on Render
- Select the same repo
- Configure root directory: `frontend`
- Add environment variable `VITE_API_URL`

### Option 3: Heroku (Backend) + Vercel (Frontend)

#### Backend (Heroku)

1. **Install Heroku CLI**
```bash
npm install -g heroku
```

2. **Login**
```bash
heroku login
```

3. **Create App**
```bash
heroku create forgeai-backend
```

4. **Create `Procfile`**
```
web: uvicorn backend.main:app --host 0.0.0.0 --port $PORT
```

5. **Set Environment Variables**
```bash
heroku config:set OPENAI_API_KEY=your-key
```

6. **Deploy**
```bash
git push heroku main
```

#### Frontend (Vercel)
- Same as Option 1

### Option 4: Docker Compose (Self-Hosted)

1. **Create `Dockerfile.backend`**
```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

2. **Create `Dockerfile.frontend`**
```dockerfile
FROM node:18-alpine as builder

WORKDIR /app
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ .
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

3. **Create `docker-compose.yml`**
```yaml
version: '3.8'

services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile.backend
    ports:
      - "8000:8000"
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
    volumes:
      - ./data:/app/data
      - ./artifacts:/app/artifacts

  frontend:
    build:
      context: .
      dockerfile: Dockerfile.frontend
    ports:
      - "3000:80"
    depends_on:
      - backend
```

4. **Deploy**
```bash
docker-compose up -d
```

### Option 5: GitHub Pages (Frontend Only - Free)

1. **Build Frontend**
```bash
cd frontend
npm run build
```

2. **Configure `vite.config.ts`**
```typescript
export default defineConfig({
  base: '/forgeai/',  // Your repo name
  ...
})
```

3. **Push to GitHub**
```bash
git add .
git commit -m "Add frontend build"
git push
```

4. **Enable GitHub Pages**
- Go to repo Settings → Pages
- Source: Deploy from a branch
- Branch: gh-pages / (root)
- Save

5. **Note:** Backend will need separate hosting

## Environment Variables

### Required for All Deployments

**Backend:**
```bash
# Choose one LLM
OLLAMA_BASE_URL=http://localhost:11434
# OR
OPENAI_API_KEY=sk-your-key-here

# Model settings
PRIMARY_MODEL=llama3.2:3b
JUDGE_MODEL=llama3.2:3b

# Evaluation
MAX_ITERATIONS=3
JUDGE_COUNT=3
```

**Frontend:**
```bash
# API URL (update to your backend URL)
VITE_API_URL=https://your-backend-url.com
```

## Quick Deployment (Recommended for Demo)

### Using Vercel + Railway (Free Tiers)

**Step 1: Deploy Backend to Railway**
```bash
# Install Railway CLI
npm install -g @railway/cli

# Login
railway login

# Initialize
railway init

# Add environment variables in Railway dashboard
# Deploy
railway up
```

**Step 2: Deploy Frontend to Vercel**
```bash
# Install Vercel CLI
npm install -g vercel

# Deploy
cd frontend
vercel

# Update vite.config.ts proxy to Railway URL
vercel --prod
```

**Step 3: Update Demo Data**
- Ensure demo documents are in repo
- Pre-run builds to generate artifacts
- Or configure to generate on first run

## Cost Comparison

| Platform | Backend | Frontend | Cost/Month | Notes |
|----------|---------|----------|------------|-------|
| Vercel + Railway | Railway | Vercel | $0 (free tier) | Recommended for demo |
| Render (Both) | Render | Render | $0 (free tier) | Easy setup |
| Heroku + Vercel | Heroku | Vercel | $7+ | Heroku not free anymore |
| Self-Hosted | VPS | VPS | $5-20 | Full control |
| GitHub Pages | N/A | GitHub Pages | $0 | Frontend only |

## Monitoring

### Backend Monitoring
- Add logging: `import logging; logging.basicConfig(level=logging.INFO)`
- Use health check: `GET /health`
- Monitor errors in platform dashboard

### Frontend Monitoring
- Use error tracking (Sentry optional)
- Monitor build logs in Vercel dashboard
- Check console for runtime errors

## Backup Strategy

### Database/State
- Currently uses in-memory state (no database)
- Artifacts stored in file system
- For production: Add database or cloud storage

### Backups
- Git repository is backup
- Artifacts can be regenerated
- Documents are in repo

## SSL/HTTPS

All platforms provide:
- Automatic SSL certificates
- HTTPS by default
- No manual configuration needed

## Custom Domain (Optional)

### Vercel
- Go to project settings
- Add custom domain
- Configure DNS (CNAME)

### Railway
- Go to project settings
- Add custom domain
- Configure DNS

### Render
- Go to service settings
- Add custom domain
- Configure DNS

## Troubleshooting

### Common Issues

**Backend won't start:**
- Check environment variables
- Verify Python version
- Check port is not in use
- Review logs in platform dashboard

**Frontend can't reach backend:**
- Check CORS configuration
- Verify API URL is correct
- Check proxy configuration
- Review browser console for errors

**Build fails:**
- Check dependencies are installed
- Verify Python/Node versions
- Review build logs
- Check for missing files

**Deployment fails:**
- Check git remote is correct
- Verify branch is pushed
- Review platform logs
- Check for syntax errors

## Performance Optimization

### Backend
- Use Gunicorn with multiple workers
- Enable caching
- Optimize database queries
- Use CDN for static files

### Frontend
- Enable code splitting
- Lazy load components
- Optimize images
- Use service workers

## Security

### Checklist
- [ ] Environment variables are set
- [ ] API keys are not in code
- [ ] CORS is configured correctly
- [ ] Rate limiting is enabled (if needed)
- [ ] Input validation is in place
- [ ] HTTPS is enforced
- [ ] Dependencies are up to date

## Scaling

### Horizontal Scaling
- Add more workers
- Use load balancer
- Deploy to multiple regions

### Vertical Scaling
- Increase CPU/RAM
- Use larger instance types
- Optimize code

## Support

### Platform Support
- Vercel: https://vercel.com/support
- Railway: https://docs.railway.app
- Render: https://render.com/docs
- Heroku: https://devcenter.heroku.com

### Community
- Discord communities
- Stack Overflow
- GitHub Issues

## Recommendation for Assignment

**For the demo submission, use:**
- **Vercel** for frontend (free, easy, fast)
- **Railway** for backend (free tier, good for Python)
- **OpenAI API** for LLM (reliable, no local setup needed)

This combination is:
- ✅ Free to use
- ✅ Easy to set up
- ✅ Reliable for demos
- ✅ Quick to deploy
- ✅ Good documentation

**Alternative if you want local:**
- Keep backend local
- Deploy only frontend to Vercel/GitHub Pages
- Use ngrok for local backend tunneling

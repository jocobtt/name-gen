# Baby Name Generator - Todo List

## Critical Bug Fixes (High Priority)
- [ ] Fix function naming conflict in app.py:85-92 - `NameCreator()` endpoint collides with class definition
- [ ] Fix incomplete `generate_names()` implementation in open_gen.py (undefined variables)
- [X] Standardize environment variables (OPENAI_API_KEY vs OPENAI_API_KEY)
- [ ] Fix langchain_generator endpoint method signature conflict with MLflow

## Infrastructure & DevOps
- [ ] Build out docker compose for local development (frontend + API + optional databases)
- [ ] Add health check endpoints for all services
- [ ] Set up secret management (GCP Secret Manager or similar) for API keys
- [ ] Configure proper CORS policies (remove allow_origins=["*"])
- [ ] Update Terraform to deploy current architecture (remove old Streamlit references)
- [ ] Add API authentication/rate limiting (API keys or JWT)
- [ ] Set up CI/CD pipeline (GitHub Actions for tests + deployment)
- [ ] Add environment-specific configs (dev/staging/prod)

## Model Infrastructure & Performance
- [ ] Make model utilize vllm or TGI (Text Generation Inference) for running inference locally
- [ ] Integrate existing hug_torch.py Hugging Face model into API endpoints
- [ ] Add model versioning and registry (MLflow Model Registry)
- [ ] Implement model caching/warming to reduce cold start latency
- [ ] Add GPU support configuration for Dockerfile (optional CUDA)
- [ ] Migrate from pickle to safer serialization (joblib or ONNX)
- [ ] Test and optimize 4-bit quantization performance
- [ ] Add model serving metrics (latency, throughput, memory usage)

## Open Source LLMs Integration
- [ ] Deploy Qwen2.5-1.5B-Instruct model to production API
- [ ] Test alternative open-source models (Llama 3.2, Mistral, Phi-3)
- [ ] Integrate usage with ollama
- [ ] Fine-tune model with LoRA on baby_names dataset
- [ ] Create model comparison dashboard (quality vs cost vs speed)
- [ ] Implement model selection endpoint (let users choose generation method)
- [ ] Add fallback model strategy (if primary fails, use backup)

## Evaluation & Quality Assurance
- [ ] Build evaluation framework for name generation quality
- [ ] Define metrics (creativity, pronounceability, cultural appropriateness, diversity)
- [ ] Create test dataset with human-rated names
- [ ] Add automated testing for API endpoints (pytest + httpx)
- [ ] Implement A/B testing framework for prompt variations
- [ ] Add logging and monitoring (structured logging with correlation IDs)
- [ ] Set up error tracking (Sentry or similar)
- [ ] Create model evaluation pipeline (automated scoring)

## Prompt Engineering & Improvements
- [ ] Document all current prompts in versioned files
- [ ] Implement few-shot learning with curated examples
- [ ] Test chain-of-thought prompting for meaning/origin generation
- [ ] Add prompt templates with variables (gender, style, culture, etc.)
- [ ] Create prompt evaluation suite (test prompt variations)
- [ ] Implement prompt versioning and A/B testing
- [ ] Add user preference inputs (name length, starting letter, cultural origin)

## Agentic/Advanced AI Features
- [ ] Make it all agentic with LangGraph or CrewAI or smolagents
- [ ] Design multi-agent workflow (researcher → generator → critic → refiner)
- [ ] Add ReAct pattern for iterative name refinement
- [ ] Implement memory/context for multi-turn name generation sessions
- [ ] Add semantic search over generated names (Pinecone vector DB)
- [ ] Build feedback loop from user ratings to improve generation
- [ ] Create "explanation agent" to provide detailed name etymology

## Frontend Migration & UI/UX
- [ ] Change from Vue to Next.js/React based app
- [ ] Set up Next.js 15 with App Router
- [ ] Choose UI library (shadcn/ui, MUI, or Tailwind)
- [ ] Migrate existing Vue components to React
- [ ] Add state management (Zustand or React Context)
- [ ] Implement server components for better performance
- [ ] Add streaming UI for real-time generation
- [ ] Build mobile-responsive design system
- [ ] Add dark mode toggle

## Features & User Experience
- [ ] Implement user authentication (OAuth or email/password)
- [ ] Add user profiles to save favorite names
- [ ] Build upvote/feedback system for name rankings
- [ ] Add name collections/lists (users can organize favorites)
- [ ] Implement name sharing (shareable links)
- [ ] Add batch generation (generate 10-20 names at once)
- [ ] Build "similar names" feature using embeddings
- [ ] Add pronunciation guide (IPA or audio)
- [ ] Implement cultural origin filters
- [ ] Add name meaning search/database
- [ ] Build "name blending" advanced UI (combine parent names)

## Data & Analytics
- [ ] Set up analytics pipeline (PostHog, Mixpanel, or self-hosted)
- [ ] Track user behavior (most popular generation methods)
- [ ] Implement feedback collection with structured data
- [ ] Build admin dashboard for usage metrics
- [ ] Add data export capabilities (user's saved names)
- [ ] Create dataset versioning for model training data

## Documentation & Developer Experience
- [ ] Write API documentation (OpenAPI/Swagger improvements)
- [ ] Add inline code documentation (docstrings)
- [ ] Create architecture decision records (ADRs)
- [ ] Write deployment guide (local → staging → production)
- [ ] Add contributing guidelines
- [ ] Create development environment setup script
- [ ] Document model training/fine-tuning process
- [ ] Add troubleshooting guide

## Security & Compliance
- [ ] Implement rate limiting per user/IP
- [ ] Add input validation and sanitization
- [ ] Set up security headers (HSTS, CSP, etc.)
- [ ] Scan dependencies for vulnerabilities (Dependabot)
- [ ] Add GDPR compliance features (data deletion, export)
- [ ] Implement API request signing for service-to-service calls
- [ ] Set up WAF (Web Application Firewall) rules

## Performance Optimization
- [ ] Add Redis caching for frequent requests
- [ ] Implement CDN for frontend assets
- [ ] Optimize Docker images (multi-stage builds, layer caching)
- [ ] Add database connection pooling if using DB
- [ ] Implement lazy loading for frontend components
- [ ] Add service worker for offline capabilities
- [ ] Optimize bundle size (code splitting, tree shaking)

## Future Exploration
- [ ] Experiment with diffusion models for unique name generation
- [ ] Add voice interface (text-to-speech for name pronunciation)
- [ ] Build browser extension for generating names anywhere
- [ ] Create API marketplace listing (RapidAPI or similar)
- [ ] Add internationalization (i18n) for multi-language support
- [ ] Explore blockchain/NFT for unique name ownership (if relevant)
- [ ] Build plugin system for custom generation methods 
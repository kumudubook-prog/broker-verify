# Deploy to Streamlit Cloud

## Prerequisites

1. **GitHub Account** - Required to connect your repo to Streamlit Cloud
2. **Code Pushed to GitHub** - Your broker-verify repo must be on GitHub
3. **Streamlit Cloud Account** - Free account at [share.streamlit.io](https://share.streamlit.io)

## Step-by-Step Deployment

### 1. Push Code to GitHub

If not already done, push your repo to GitHub:

```bash
cd /home/orion/Desktop/broker-verify

# Initialize git if needed
git init
git add .
git commit -m "Add broker-verify app with Streamlit deployment"

# Add remote and push (replace YOUR_USERNAME and YOUR_REPO)
git remote add origin https://github.com/YOUR_USERNAME/broker-verify.git
git branch -M main
git push -u origin main
```

### 2. Sign Up for Streamlit Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io)
2. Click "Sign up" or "Sign in with GitHub"
3. Authorize Streamlit to access your GitHub account
4. Accept permissions

### 3. Deploy Your App

1. After logging in, click **"New app"** button
2. Fill in the deployment form:
   - **Repository**: `YOUR_USERNAME/broker-verify`
   - **Branch**: `main`
   - **Main file path**: `streamlit_app.py`
3. Click **"Deploy"**

Streamlit will build and deploy your app. This takes 2-5 minutes on first deployment.

### 4. Access Your App

Once deployed, your app will be available at:
```
https://broker-verify-YOUR_USERNAME.streamlit.app
```

Streamlit will display the URL after deployment completes.

## What's Configured

✅ **Entry Point**: `streamlit_app.py` at repo root  
✅ **Dependencies**: `requirements.txt` with all packages  
✅ **Config**: `.streamlit/config.toml` for UI settings  
✅ **Python Version**: 3.12 (from `.python-version`)  

## Features Available on Streamlit Cloud

The deployed app includes:

### 📥 Intake Tab
- Load Odoo screenshots (PNG/JPG)
- Load Odoo YAML export
- Load CSV/Excel exports
- Manual agency data entry
- Auto-fill from documents

### 📄 Documents Tab
- Upload PDFs and images
- OCR parsing via Docling
- Document preview

### ✅ Verify Tab
- Run deterministic verification
- Filter by status (PASS/FAIL/SKIP/ERROR)
- Human-in-the-loop overrides
- Detailed finding reports

### 📤 Export Tab
- Download JSON reports
- Download text summaries
- Download PDF verification reports
- Download CSV/Excel reports

## LLM Configuration (Free Options)

The app supports free LLM providers:

### Option 1: Google Gemini (Easiest)
1. Get free API key: [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
2. Enter key in app sidebar
3. No local setup needed

### Option 2: Ollama (Local Only)
- Requires local Ollama installation
- Not available on Streamlit Cloud
- For local testing only

## Limitations on Streamlit Cloud

- **Memory**: ~1 GB available
- **CPU**: Shared, medium-tier
- **Timeout**: 60-minute sessions
- **Storage**: Uploaded files cleared after session
- **Cold Starts**: First request may take 10-30 seconds

**Workaround for Large Files**: 
- Split large PDFs before upload
- Process one document at a time
- Use smaller image files

## Secrets & Environment Variables

To add API keys securely:

1. Go to your app on Streamlit Cloud
2. Click **Settings** → **Secrets**
3. Add secrets in TOML format:

```toml
llm_api_key = "your-gemini-key-here"
llm_provider = "Gemini"
```

Then access in your app:

```python
import streamlit as st
api_key = st.secrets.get("llm_api_key")
```

## Troubleshooting

### App Won't Deploy
- Check GitHub repo visibility (must be public or Streamlit has access)
- Verify `requirements.txt` has all dependencies
- Check `.python-version` is set to 3.12

### "Module not found" Error
- `streamlit_app.py` must be at repo root
- Check `sys.path.insert(0, str(Path(__file__).parent / "src"))` in entry point
- Verify all imports use correct package names

### Slow or Crashing
- Large PDFs: Split into smaller files
- Too many documents: Process in batches
- Memory issue: Restart app (Settings → Reboot)

### LLM Not Working
- Verify API key in settings
- Check LLM Base URL in sidebar
- Ensure model name matches provider

## Monitoring & Updates

### View Logs
1. Go to app settings on Streamlit Cloud
2. Click **View logs** to see real-time output

### Update Code
1. Push changes to GitHub
2. Streamlit auto-detects and redeploys
3. Deployment usually completes in 1-2 minutes

### Manual Redeploy
1. Go to app settings
2. Click **Reboot app**

## Example URLs

After deployment, you'll have:
- **App URL**: `https://broker-verify-USERNAME.streamlit.app`
- **Settings**: `https://broker-verify-USERNAME.streamlit.app/settings`
- **Share URL**: Auto-generated sharing link

## Free Tier Quotas

- **1 app** (upgrade for more)
- **1 GB memory** per app
- **Limited CPU** (shared)
- **Unlimited monthly pageviews**
- **Unlimited sessions** (60-min timeout)

## Next Steps

After deployment:

1. **Test the app** at your Streamlit Cloud URL
2. **Share with users** - Just send them the app URL
3. **Monitor performance** - Check logs regularly
4. **Add secrets** - Store API keys securely
5. **Enable notifications** - Get alerts for crashes

## Support

- **Streamlit Docs**: [docs.streamlit.io](https://docs.streamlit.io)
- **Community Forum**: [discuss.streamlit.io](https://discuss.streamlit.io)
- **Issues**: Check app logs via Streamlit Cloud dashboard

---

**Your app is now live and accessible to anyone with the URL!** 🚀

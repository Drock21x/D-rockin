import express from 'express';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const app = express();
const PORT = process.env.PORT || 8787;
const __dirname = path.dirname(fileURLToPath(import.meta.url));
app.use(express.json({ limit: '15mb' }));

app.get('/api/health', (_req, res) => res.json({
  ok: true,
  app: 'D-rockin&rollin',
  providers: {
    replicate: Boolean(process.env.REPLICATE_API_TOKEN),
    musicModel: Boolean(process.env.REPLICATE_MUSIC_MODEL),
    videoModel: Boolean(process.env.REPLICATE_VIDEO_MODEL)
  }
}));

async function createReplicatePrediction(model, input) {
  const token = process.env.REPLICATE_API_TOKEN;
  if (!token) throw new Error('Add REPLICATE_API_TOKEN to the server environment first.');
  if (!model || !model.includes('/')) throw new Error('Configure the model name in the server environment.');
  const response = await fetch(`https://api.replicate.com/v1/models/${model}/predictions`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json', Prefer: 'wait=5' },
    body: JSON.stringify({ input })
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || data.title || 'The AI provider rejected the request.');
  return data;
}

app.post('/api/generate/music', async (req, res) => {
  try {
    const prompt = String(req.body?.prompt || '').trim();
    if (!prompt) return res.status(400).json({ error: 'Describe the music you want to create.' });
    const prediction = await createReplicatePrediction(process.env.REPLICATE_MUSIC_MODEL, {
      prompt,
      model_version: req.body?.model_version
    });
    res.status(202).json({ prediction });
  } catch (error) { res.status(503).json({ error: error.message }); }
});

app.post('/api/generate/video', async (req, res) => {
  try {
    const prompt = String(req.body?.prompt || '').trim();
    if (!prompt) return res.status(400).json({ error: 'Describe the video you want to create.' });
    const prediction = await createReplicatePrediction(process.env.REPLICATE_VIDEO_MODEL, {
      prompt,
      ...(req.body?.image ? { image: req.body.image } : {})
    });
    res.status(202).json({ prediction });
  } catch (error) { res.status(503).json({ error: error.message }); }
});

app.get('/api/predictions/:id', async (req, res) => {
  try {
    const token = process.env.REPLICATE_API_TOKEN;
    if (!token) return res.status(503).json({ error: 'AI provider is not configured.' });
    const response = await fetch(`https://api.replicate.com/v1/predictions/${encodeURIComponent(req.params.id)}`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    const data = await response.json();
    if (!response.ok) return res.status(response.status).json({ error: data.detail || 'Could not retrieve generation.' });
    res.json(data);
  } catch (error) { res.status(500).json({ error: error.message }); }
});

if (process.env.NODE_ENV === 'production') {
  app.use(express.static(path.join(__dirname, '../dist')));
  app.get('*', (_req, res) => res.sendFile(path.join(__dirname, '../dist/index.html')));
}
app.listen(PORT, () => console.log(`D-rockin&rollin server listening on ${PORT}`));

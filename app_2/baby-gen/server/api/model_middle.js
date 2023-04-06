const axios = require('axios');
const { Router } = require('express');
const router = Router();

router.post('/openai', async (req, res) => {
  try {
    const prompt = req.body.prompt;

    // Make a request to the OpenAI API using the Python script
    const openaiResponse = await axios.post('http://localhost:5000/generate', { prompt });

    res.json(openaiResponse.data);
  } catch (error) {
    console.error(error);
    res.status(500).json({ message: 'Error communicating with the OpenAI API' });
  }
});

module.exports = {
  path: '/api',
  handler: router
};
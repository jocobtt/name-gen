const express = require('express');
const app = express();
const bodyParser = require('body-parser');
// import axios
const axios = require('axios');
// find a way to load my generate_names function
// load our openai api key
const openai_api_key = process.env.OPENAI_API_KEY;

app.use(bodyParser.json());

const origins = [
    'http://localhost',
    'http://localhost:8000',
]

// https://vercel.com/guides/using-express-with-vercel

// enable cors 
app.use(function (req, res, next) {
    res.header("Access-Control-Allow-Origin", origins);
    res.header("Access-Control-Allow-Headers", "Origin, X-Requested-With, Content-Type, Accept");
    next();
});

app.get('/', function(req, res) {
    res.send("Welcome to the baby name generator API");
});

app.post()

app.post('/random_generator', function(req, res) {
    const { gender } = req.body;
    const name = generate_name(gender);
    res.json({ name });
});

app.post('/llm', async function(req, res) {
    const { gender } = req.body;
    const name = generateName(gender);
    return name;
    // double check that this is right
    
});

app.listen(8000, function() {
    console.log('Baby name generator API listening on port 8000!');
});

// define generate name function 
async function generateName(gender); { 
    try {
      console.log("Gender:", this.gender);
      const prompt = `You are the world's most inspiring and refined name giver for newly born babies. Generate a name for a ${this.gender} baby. Names should be as dignified as possible. Do not repeat names or favor names of certain regions or meanings. Names should include all regions, including Asia. Limit the meaning to one sentence. Return the name in the following json format:   {
  name: "",
  meaning: "",
  origin: "",
  uniqueness: 0.0,
  }`; // return the name in json format so we don't get inconsistent results
      // json format: name: "name", name meaning: "name meaning", name origin: "name origin", uniquness: "uniquness"
      // 

      const requestOptions = {
        model: "gpt-3.5-turbo", 
        //prompt: prompt,
        messages: [
          { role: "system", content: prompt },
          //{ role: "assistant", content: 'rewrite:' },
        ],
        temperature: .5,
        max_tokens: 100,
        top_p: 1,
        frequency_penalty: 1.0,
        presence_penalty: 0.8,
      };
      console.log("request options:", requestOptions);
      const response = await axios.post(
        "https://api.openai.com/v1/chat/completions",
        requestOptions,
        {
          headers: {
            Authorization: `Bearer ${VITE_OPENAI_API_KEY}`,
            Accept: "application/json",
          },
        }
      );
      console.log("response:", response);
      const answer = response.data.choices[0].message.content;
      console.log(answer);
      const parsedOutput = JSON.parse(answer);
      this.modelOutput = parsedOutput;
    } catch (error) {
      console.log(error);
    }
  };

// generate name function 
async function generate_name(gender); {
    // load the pickle file 
    
    // then run the generate name function
};
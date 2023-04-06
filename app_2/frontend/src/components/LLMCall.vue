<template>
    <div>
      <div class="model">
        <div class="model__title">
          <h1>👶 Generate a Baby Name Using LLM's </h1>
        </div>
        <div class="model__content">
          <div class="model__content__right">
            <div class="model__content__right__input">
              <h2>Input gender here</h2>
              <label for="gender">Gender: </label>
                <input type="text" v-model.trim="gender" class="form-control"/>
            </div>
            <div class="model__content__right__button">
              <button @click="generateName" type="button" class="btn btn-success btn-block mt-3">Generate Name!</button>
            <div v-if="modelOutput">
            <p>The top 5 generated baby names are: {{ modelOutput }}</p>
        </div>
            </div>
            <div class="model__content__right__description">
              <p>This model is a randomly generated name using Large Language Models!</p>
            </div>
          </div>
        </div>
      </div>
    </div>
    </template>
    
    <script>
import axios from "axios";
// if running on vercel use process.env instead of import.meta.env
// conditional statement to check if running on vercel or not
if (process.env.VERCEL_ENV) {
  const VITE_OPENAI_API_KEY = process.env.VITE_OPENAI_API_KEY;
} else {
  const VITE_OPENAI_API_KEY = import.meta.env.VITE_OPENAI_API_KEY;
};

//console.log("OPENAI_API_KEY:", import.meta.env.VITE_OPENAI_API_KEY)
export default {
  name: "LLMModel",
  data() {
    return {
      gender: "",
      modelOutput: "",
    };
  },
  methods: {
    async generateName() { 
      try {
        console.log("Gender:", this.gender);
        const prompt = `You are the world's most creative and inspiring name creator for newly born babies. Generate a name for a ${this.gender} baby. Be as creative as possible. Limit the meaning to one sentence. Return the name in the following json format:   {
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
          temperature: 1.0,
          max_tokens: 100,
          top_p: 1,
          frequency_penalty: 0.0,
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
        this.modelOutput = answer;
      } catch (error) {
        console.log(error);
      }
    },
  },
};
</script>

 <!-- https://www.bacancytechnology.com/blog/chatgpt-integration-with-node-and-vue -->

  
  <style>
  #app {
    font-family: Avenir, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-align: center;
    color: #2c3e50;
    max-width: 720px;
    margin: 100px auto;
    padding: 0 20px;
  }
  svg {
    /* important for responsiveness */
    display: block;
    fill: none;
    stroke: none;
    width: 100%;
    height: 100%;
    overflow: visible;
  }
  .buttons {
    margin-top: 2rem;
  }
  </style>
  
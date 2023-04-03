<template>
    <div class="model">
        <h1>👶 Generate a Baby Name Using LLM's </h1>
            <h2>Input gender here</h2>
            <!-- <label for="gender">Gender: </label> -->
              <input type="text" v-model="gender" class="form-control" placeholder="Enter gender of baby"/>
          <div class="buttons">
            <button @click="generateName">Generate Name!</button>
          </div>
          <div v-if="modelOutput">
            <p>The generated baby name is: {{ modelOutput }}</p>
          </div>
          <!-- <div class="model__content__right__description">
            <p>This model is a randomly generated name using Large Language Models!</p>
          </div> -->
    </div>
</template>
  
<script>
import axios from "axios";
import dotenv from "dotenv";
dotenv.config();
  
console.log("process.env.OPENAI_API_KEY:", process.env.VUE_APP_OPENAI_API_KEY)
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
        const prompt = `You are the world's most creative and inspiring name creator for newly born babies. Generate a name for a ${this.gender} baby. Be as creative as possible. You can do this!`;
        const requestOptions = {
          model: "gpt-3.5-turbo", 
          messages: [
            { role: "system", content: prompt },
            { role: "assistant", content: 'rewrite:' },
          ],
          temperature: 1.0,
          max_tokens: 50,
          top_p: 1,
          frequency_penalty: 0.0,
          presence_penalty: 0.8,
        };
        console.log("request options:", requestOptions);
        const response = await axios.post(
          "http:localhost:5000/gpt3",
          requestOptions,
          {
            headers: {
              Authorization: `Bearer ${process.env.VUE_APP_OPENAI_API_KEY}`,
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
// https://www.bacancytechnology.com/blog/chatgpt-integration-with-node-and-vue
</script>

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
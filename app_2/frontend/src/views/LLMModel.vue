<template>
  <div class="model">
    <h1>👶 Generate a Baby Name </h1>
    <h2>Input gender here</h2>
    <v-container fluid>
      <v-row>
        <v-col cols="12" class="text-center">
          <v-btn-toggle v-model="gender" mandatory>
            <v-btn value="girl">Girl</v-btn>
            <v-btn value="boy">Boy</v-btn>
            <v-btn value="unisex">Unisex</v-btn>
          </v-btn-toggle>
        </v-col>
      </v-row>
    </v-container>
    <div class="buttons">
      <v-btn color="blue" @click="generateName">Generate Name!</v-btn>
    </div>
    <Transition name="fade">
      <div v-if="modelOutput">
        <v-card class="mx-auto my-4" max-width="500">
          <v-card-title class="headline">Generated Baby Name:</v-card-title>
          <v-card-text class="text-center">{{ modelOutput }}</v-card-text>
        </v-card>
      </div>
  </Transition>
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
 
 .input-container {
   display: flex;
   justify-content: center;
   margin-bottom: 1rem;
 }
 
 input.form-control {
   width: 100%;
   max-width: 500px;
   padding: 0.5rem 1rem;
   font-size: 1rem;
   border: 2px solid #ced4da;
   border-radius: 5px;
   outline: none;
 }
 
 input.form-control:focus {
   border-color: #80bdff;
   box-shadow: 0 0 0 0.2rem rgba(0, 123, 255, 0.25);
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
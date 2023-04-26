<template>
  <div class="model">
    <h1>👶🏻 Generate a Baby Name </h1>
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
          <v-card-text class="text-center">
            <div><strong>Name:</strong> {{ modelOutput.name }}</div>
            <div><strong>Meaning:</strong> {{ modelOutput.meaning }}</div>
            <div><strong>Origin:</strong> {{ modelOutput.origin }}</div>
            <div><strong>Uniqueness:</strong> {{ modelOutput.uniqueness }}</div>
          </v-card-text>
        </v-card>
      </div>
  </Transition>
  </div>
</template>
  
<script>
import axios from "axios";
// if running on vercel use process.env instead of import.meta.env
// conditional statement to check if running on vercel or not

// const VITE_OPENAI_API_KEY = import.meta.env.VITE_OPENAI_API_KEY;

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
        const data = {
          gender: this.gender
        };
        // console.log("request options:", requestOptions);
        const response = await axios.post(
          "/llm_generator",
          data,
        );
        console.log("response:", response);
        const answer = response.data;
        console.log(answer);
        // const parsedOutput = JSON.parse(answer);
        this.modelOutput = answer;
      } catch (error) {
        console.log(error);
      }
    },
    watch: {
      gender() {
        this.generateName();
      },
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

       <!-- input for slider to handle the randomness of the name/uniqueness of name
      <v-row>
        <v-col cols="12" class="text-center">     <div>Randomness: {{ randomness }}</div>
    <v-slider
      v-model="randomness"
      min="0.1"
      max="1.0"
      step="0.1"
      color="blue"
      thumb-label="always"
    ></v-slider></v-col></v-row> -->
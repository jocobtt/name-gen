<template>
<div>
  <div class="model">
    <div class="model__title">
      <h1>👶 Generate a Baby Name Using LLM's </h1>
    </div>
    <div class="model__content">
      <div class="model__content__right">
        <div class="model__content__right__input">
          <h2>Input rent price here</h2>
          <label for="field1">Gender: </label>
            <input type="text" v-model="field1" class="form-control"/>
        </div>
        <div class="model__content__right__button">
          <button @click="generateName" type ="generate" class = "btn btn-success btn-block mt-3">Generate Name!</button>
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
<Footer />
</template>

<script>
import axios from "axios";
import Footer from "../components/AppFooter.vue";

const prompt = `Generate a name for a ${gender} baby. Use this database as a reference for names: use huggingface embeddings`;
export default {
  name: "Random_Name",
  components: {
    Footer,
  },
  data() {
    return {
      field1: "",
      modelOutput: "",
    };
  },
  methods: {
    async generateName() {
      try {
        const response = await axios.post(
          "https://api.openai.com/v1/chat/completions", 
          {
        model: "gpt-3.5-turbo", // use gpt-4
        messages: [
          { role: "system", content: prompt },
          { role: "assistant", content: 'rewrite:' },
        ],
        temperature: 1.0,
        max_tokens: 5,
        top_p: 1,
        frequency_penalty: 0.0,
        presence_penalty: 0.8,
      },
      {
        headers: {
          Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
          Accept: "application/json",
        },
      }
        );
        this.modelOutput = response.data.output;
      } catch (error) {
        console.log(error);
      }
    },
  },
};

const answer = openAIRes.data.choices[0].message.content;
console.log(answer)
</script>
<template>
<div>
  <div class="model">
    <div class="model__title">
      <h1>👶 Generate a Baby Name </h1>
    </div>
    <div class="model__content">
      <div class="model__content__right">
        <div class="model__content__right__input">
          <h2>Input baby's gender here</h2>
          <label for="gender">Gender: </label>
            <input type="text" v-model="gender" placeholder="Enter the gender of the baby" class="form-control"/>
        </div>
        <div class="model__content__right__button">
          <button @click="generateName" type ="generate" class = "btn btn-success btn-block mt-3">Generate Name!</button>
        <div v-if="modelOutput">
        <p>The top 5 generated baby names are: {{ modelOutput }}</p>
    </div>
        </div>
        <div class="model__content__right__description">
          <p>This model is a randomly generated name using a Large Language Model! If you want to learn more go to the about page.</p>
        </div>
      </div>
    </div>
  </div>
</div>
<Footer />
</template>

<script>
//import axios from "axios";
import Footer from "../components/AppFooter.vue";
import { HfInference } from "@huggingface/inference";
import doenv from "dotenv";
doenv.config();
const hf = new HfInference(process.env.HF_API_KEY);
export default {
  name: "Random_Name",
  components: {
    Footer,
  },
  data() {
    return {
      gender: "",
      modelOutput: "",
    };
  },
  methods: {
    async generateName() {
      try {
        const response = await hf.textGeneration({
          model: "gpt2",
          inputs: `Generate 5 names for a baby {{ gender }}.`
        });
        this.modelOutput = response.data.output;
      } catch (error) {
        console.log(error);
      }
    },
  },
};
</script>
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
          <label for="field1">Gender: </label>
            <input type="text" v-model="field1" placeholder="Enter the gender of the baby" class="form-control"/>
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
</template>

<script>
import axios from "axios";
export default {
  name: "Random_Name",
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
          "http://localhost:5000/predict", // change this to your API endpoint URL
          { input: this.field1 }
        );
        this.modelOutput = response.data.output;
      } catch (error) {
        console.log(error);
      }
    },
  },
};
</script>
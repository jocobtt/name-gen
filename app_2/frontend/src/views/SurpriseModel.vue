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
          <v-card-text class="text-center">{{ modelOutput }}</v-card-text>
        </v-card>
      </div>
  </Transition>
  </div>
</template>
  
<script>
export default {
  name: "SurpriseModel",
  data() {
    return {
      gender: "",
      modelOutput: "",
    };
  },
  methods: {
    generateName() {
      if (this.gender === "boy") {
        this.modelOutput = "You are going to be grandparents!";
      } else if (this.gender === "girl") {
        this.modelOutput = "You are going to be grandparents!";
      }
      else {
        this.modelOutput = "You are going to be grandparents!";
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


<style scoped>
.radio-style {
  border-radius: 50%;
  width: 80px;
  height: 80px;
  display: flex;
  justify-content: center;
  align-items: center;
}
</style>
<!-- <style>
html,
body {
  height: 100%;
  margin: 0;
}

body {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

#app {
  width: 80%;
  max-width: 720px;
  font-family: Avenir, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-align: center;
  color: #2c3e50;
  padding: 2rem;
  background-color: #f8f9fa;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

.input-container {
  display: flex;
  justify-content: center;
  margin-bottom: 1.5rem;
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

/* Media query for extra small devices (phones) */
@media (max-width: 575.98px) {
  #app {
    width: 100%;
  }
}

/* Media query for small devices (tablets) */
@media (min-width: 576px) and (max-width: 767.98px) {
  #app {
    width: 90%;
  }
}
</style> -->


<template>
  <div class="model">
    <h1>👶 Generate a Baby Name </h1>
    <h2>Input gender here</h2>
    <div class="input-container">
      <input type="text" v-model="gender" class="form-control" placeholder="Enter gender of baby" />
    </div>
    <div class="buttons">
      <button @click="generateName">Generate Name!</button>
    </div>
    <Transition name="fade">
    <div v-if="modelOutput">
      <p>The generated baby name is: {{ modelOutput }}</p>
    </div>
  </Transition>
  </div>
</template>
  
<script>
export default {
  name: "App",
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
    },
  },
};
</script>

<style>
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
</style>

<!-- <style>
#app {
  font-family: 'Montserrat', sans-serif;
  text-align: center;
  color: #2c3e50;
  max-width: 720px;
  margin: 100px auto;
  padding: 0 20px;
  background-color: #f8f9fa;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

h1 {
  font-size: 2.5rem;
  color: #4a4a4a;
  margin-bottom: 1rem;
}

input {
  display: block;
  width: 90%;
  padding: 0.5rem 1rem;
  font-size: 1rem;
  border: 2px solid #ced4da;
  border-radius: 5px;
  margin-bottom: 1rem;
  outline: none;
}

input:focus {
  border-color: #80bdff;
  box-shadow: 0 0 0 0.2rem rgba(0, 123, 255, 0.25);
}

.buttons {
  margin-top: 1rem;
}

button {
  background-color: #007bff;
  border: none;
  color: white;
  padding: 0.5rem 1rem;
  font-size: 1rem;
  border-radius: 5px;
  cursor: pointer;
  transition: background-color 0.2s;
}

button:hover {
  background-color: #0056b3;
}

.output {
  margin-top: 2rem;
  background-color: #e9ecef;
  border-radius: 5px;
  padding: 1rem;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.5s;
}

.fade-enter,
.fade-leave-to {
  opacity: 0;
}
</style> -->


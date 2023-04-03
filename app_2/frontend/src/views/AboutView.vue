<template>
  <div class="flex flex-row items-center">
    <h1 class="text-2xl font-bold">About this project</h1>
  </div>
  <div class="text-gray-600">
    <p>
      This project is a vue/vite based application with a fastapi backend hosted on Vercel.
      The data we have comes from the US census. We build our models using a few different methods, we have 
      one that is built using huggingface transformers, one that is built using a markov chain, and one that is built using a
      custom LSTM.
    </p>
    <br>
    <p>
      Diagram can go here for model architecture
    </p>
  </div>
</template>

<script>

export default {
  name: "AboutView",
};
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

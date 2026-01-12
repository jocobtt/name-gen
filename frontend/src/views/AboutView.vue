<template>
  <v-container>
    <v-row>
      <v-col>
        <div class="flex flex-row items-center">
          <h1 class="text-2xl font-bold">About this project</h1>
        </div>
        <div class="text-gray-600">
          <p>
            This project is a vue/vite based application with a fastapi backend hosted on Vercel.
            The data we have comes from the US census. We build our models using a few different methods, we have 
            one that is built using huggingface transformers, one that is using a large language model with prompts and fine tuning, one that is built using a markov chain, and one that is built using a
            custom LSTM.
          </p>
          <br />
          <p>
            Diagram can go here for model architecture
          </p>
        </div>
      </v-col>
    </v-row>
  </v-container>
</template>

<script>

export default {
  name: "AboutView",
};
</script>

<style scoped>
h1 {
  color: #2c3e50;
}

.text-gray-600 {
  color: #718096;
}

.v-container {
  padding: 2rem;
  background-color: #f8f9fa;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}
</style>
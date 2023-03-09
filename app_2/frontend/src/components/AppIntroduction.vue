<template> 
  <div class="flex flex-col gap-4">
    <div class="flex flex-row items-center">
      <h1 class="text-2xl font-bold">Baby Name Generator</h1>
    </div>  
    <div class="text-gray-600 dark:text-gray-200">
        <p>
            This is a simple baby name generator. It uses a list of the most popular baby names in the United States from 2010 to 2019. 
            The names are sorted by popularity and then randomly selected. 
            The names are not guaranteed to be unique, but they are unlikely to be repeated. The dataset is publicly available at <a href="https://www.ssa.gov/oact/babynames/limits.html">Huggingface Baby_names repository</a>.
        </p>
        <br>
        <p>
            The names are generated using the markovify library for now. We are working on adding more models to try out.
        </p>
        </div>
  </div>
</template>

<script>
import IconBaby from '@/components/icons/baby.vue';
export default {
  name: 'AppIntroduction',
  components: {
    IconBaby,
  },
};
</script>

<style scoped>
a {
  @apply text-purple-600;
}
</style>

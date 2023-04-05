<template>
    <div class="flex items-center justify-center h-screen">
        <div class="text-4xl font-bold">
        <h1 class="text-4xl font-bold">404 - Page not found</h1>
        <p class="text-2xl">Whoops! The page you are looking for does not exist.</p>
        <router-link to="/" class="text-blue-500">Go back home</router-link>
        </div>
    </div>
</template>


<script>
export default {
  name: "NotFound",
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
  /* Set the width to 80% for larger screens */
  width: 80%;
  /* Set the maximum width for smaller screens */
  max-width: 720px;
  font-family: 'Montserrat', sans-serif;
  text-align: center;
  color: #2c3e50;
  padding: 2rem;
  background-color: #f8f9fa;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

/* Your other styles remain the same */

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
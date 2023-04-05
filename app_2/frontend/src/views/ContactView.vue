<template>
    <div class="flex flex-row items-center">
      <h1 class="text-2xl font-bold">Contact</h1>
    </div>
    <div class="text-gray-600">
      <p>
        Reach out to me on                  <a href="https://www.linkedin.com/in/jacob-braswell/">
          Linkedin!
                </a> 
      </p>
    </div>
  </template>
  
  <script>
  
  export default {
    name: "AboutView",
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
      width: 100%;
    }
  }
  </style>
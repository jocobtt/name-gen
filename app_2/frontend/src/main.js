import { createApp } from 'vue';
import './style.css'; 
// import { createPinia } from 'pinia';

import App from './App.vue';
import router from './router';


//axios.defaults.withCredentials = true;
//axios.defaults.baseURL = 'http://localhost:5000/'; // our FastAPI server

createApp(App).use(router).mount('#app');


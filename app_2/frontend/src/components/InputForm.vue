<template>
  <div class="flex flex-col gap-8">
    <div class="flex flex-col gap-4">
      <div>
        <textarea id="baby_text"
                  v-model="babyText"
                  class="block p-2.5 w-full text-sm text-gray-900 bg-gray-50 rounded-lg border border-gray-300 dark:bg-zinc-700 dark:border-zinc-600 dark:placeholder-gray-400 dark:text-white"
                  placeholder="Input gender of baby here: "
                  rows="16"></textarea>
      </div>
      <div class="flex w-full gap-2">
        <button class="bg-purple-500 hover:bg-purple-600 focus:ring-4 ring-purple-300 p-2.5 text-white rounded-lg grow"
                @click="getBabyName">Submit
        </button>
      </div>
    </div>
    <ResultDisplay :result="result"/>
  </div>
</template>

<script>
import ResultDisplay from "@/components/ResultDisplay.vue";
import names from "@/assets/sample-name.json";

export default {
  name: "InputForm",
  components: {ResultDisplay},
  data() {
    return {
      babyText: "",
      result: ""
    }
  },
  methods: {
    getNameClass() {
      fetch('http://localhost:8000/spam/predict', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          text: this.babyText
        })
      })
          .then(response => response.json())
          .then(data => {
            this.result = data.label
          })
    },
    setSampleEmail(type) {
      this.babyText = names[type]
    }
  },
  watch: {
    babyText: function () {
      this.result = "";
    }
  }
}
</script>
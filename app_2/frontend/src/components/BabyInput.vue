<template>
    <div class="model">
      <h1>👶 Generate a Baby Name </h1>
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

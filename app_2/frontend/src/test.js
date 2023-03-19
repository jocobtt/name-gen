import { HfInference } from "@huggingface/inference";
import dotenv from "dotenv";
dotenv.config();
 
const HF_ACCESS_TOKEN = process.env.HF_ACCESS_TOKEN;
const inference = new HfInference(HF_ACCESS_TOKEN);
console.log(inference);
const generateBabyName = async () => {
    const input = "generate a name for a baby boy";
    const options = {
      max_length: 1,
      temperature: 0.9,
      repetition_penalty: 3,
      num_return_sequences: 1,
    };
    const result = await inference.textGeneration({
      model: "gpt2",
      inputs: input,
      options: options,
    });
    const babyName = result.generated_text;
    console.log(`Generated baby name: ${babyName}`);
  };
  
  generateBabyName();
console.log("hello");
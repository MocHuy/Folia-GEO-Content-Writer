import { Ajv } from 'ajv';
import type { JsonSchema } from './types.ts';

const ajv=new Ajv({allErrors:true,strict:false,coerceTypes:false,removeAdditional:false});
const validators=new Map<string,ReturnType<typeof ajv.compile>>();
export function validateJson<T=unknown>(schema:JsonSchema,data:unknown,label='LLM output'):T {
  const key=JSON.stringify(schema);
  let validate=validators.get(key);
  if(!validate){validate=ajv.compile(schema);validators.set(key,validate);}
  if(!validate(data)) {
    // Paths and schema keywords only, never echo model content or input secrets.
    const paths=validate.errors?.map(error=>`${error.instancePath||'/'} ${error.keyword}`).join('; ');
    throw new Error(`${label} không hợp lệ JSON Schema: ${paths}`);
  }
  return data as T;
}
export const objectSchema=(properties:Record<string,unknown>):JsonSchema=>({type:'object',properties,required:Object.keys(properties),additionalProperties:false});
export const str={type:'string',minLength:1};
export const strings={type:'array',items:{type:'string'}};

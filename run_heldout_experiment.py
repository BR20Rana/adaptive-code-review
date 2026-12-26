import ast, json, types, hashlib, copy, math, logging, time, os
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
import gemini_adapter as adapter
project_path = Path(__file__).resolve().parent
output_path = project_path / 'outputs'


def convert_messages(messages):

    if len(messages) != 1:
        raise ValueError(
            "Only single-user-message prompts are supported"
        )

    message = messages[0]

    if message.get("role") != "user":
        raise ValueError("Expected a user message")

    content = message.get("content")

    if not isinstance(content, str):
        raise ValueError("Expected text content")

    return content

def convert_schema(schema):

    converted = {}

    supported_types = {
        "object",
        "array",
        "string",
        "integer",
        "number",
        "boolean"
    }

    for key, value in schema.items():

        if key == "type":

            if value not in supported_types:
                raise ValueError("Unsupported schema type")

            converted[key] = value.upper()

        elif key == "properties":

            converted[key] = {
                name: convert_schema(details)
                for name, details in value.items()
            }

        elif key == "items":

            converted[key] = convert_schema(value)

        elif key in {
            "required",
            "description",
            "enum"
        }:

            converted[key] = value

        elif key == "additionalProperties":

            # Not transferred to the current responseSchema
            continue

        else:

            raise ValueError(
                "Unsupported schema field: " + key
            )

    return converted

def convert_response_format(response_format):

    if response_format is None:

        return None

    if response_format.get("type") != "json_schema":

        raise ValueError(
            "Unsupported response format"
        )

    original_schema = response_format[
        "json_schema"
    ]["schema"]

    return convert_schema(original_schema)

def validate_response(data, schema):

    expected_type = schema["type"]

    if expected_type == "object":

        if not isinstance(data, dict):
            return False

        properties = schema.get("properties", {})
        required = schema.get("required", [])

        for name in required:

            if name not in data:
                return False

        if schema.get("additionalProperties") is False:

            if set(data) - set(properties):
                return False

        for name, value in data.items():

            if name in properties:

                if not validate_response(
                    value, properties[name]
                ):
                    return False

    elif expected_type == "array":

        if not isinstance(data, list):
            return False

        for item in data:

            if not validate_response(
                item, schema["items"]
            ):
                return False

    elif expected_type == "string":

        if not isinstance(data, str):
            return False

    elif expected_type == "integer":

        if type(data) is not int:
            return False

    elif expected_type == "number":

        if type(data) not in (int, float):
            return False

    elif expected_type == "boolean":

        if type(data) is not bool:
            return False

    else:

        return False

    if "enum" in schema:

        if data not in schema["enum"]:
            return False

    return True

def make_json_safe(obj):

    if isinstance(obj, dict):
        return {
            k: make_json_safe(v)
            for k, v in obj.items()
        }

    if isinstance(obj, (list, tuple)):
        return [make_json_safe(v) for v in obj]

    if hasattr(obj, "tolist"):
        return make_json_safe(obj.tolist())

    if isinstance(obj, float) and not math.isfinite(obj):
        return None

    return obj

evaluator_path = (
    project_path
    / "SWRench"
    / "swrbench"
    / "evaluation_struct.py"
)

assert evaluator_path.exists(), "Evaluator file not found"


# Record the original source fingerprint
original_bytes = evaluator_path.read_bytes()

original_hash = hashlib.sha256(
    original_bytes
).hexdigest()

assert original_hash == "b5a5781f16104684691db5844885b4039cb9e726137bfe6a43566152a1311d4b", "Evaluator source differs from pilot"
source_code = original_bytes.decode("utf-8")

source_tree = ast.parse(source_code)


# Connect strict validation to the compatibility function
def validated_run_chat(
    model,
    messages,
    temperature=0.0,
    max_tokens=None,
    response_format=None,
    max_retries=5
):

    response = run_chat(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        response_format=response_format,
        max_retries=1
    )

    if response is None:

        return None

    if response_format is not None:

        try:

            parsed_response = json.loads(response)

        except json.JSONDecodeError:

            return None

        original_schema = response_format[
            "json_schema"
        ]["schema"]

        if not validate_response(
            parsed_response,
            original_schema
        ):

            return None

    return response


# Remove only the original API import in memory
updated_statements = []
removed_imports = 0

for statement in source_tree.body:

    if (
        isinstance(statement, ast.ImportFrom)
        and statement.module == "utils"
        and len(statement.names) == 1
        and statement.names[0].name == "run_chat"
        and statement.names[0].asname is None
    ):

        removed_imports += 1

    else:

        updated_statements.append(statement)


assert removed_imports == 1, (
    "Unexpected benchmark import structure"
)

source_tree.body = updated_statements

ast.fix_missing_locations(source_tree)


# Create an independent evaluator module in memory
benchmark_evaluator = types.ModuleType(
    "benchmark_evaluator"
)

benchmark_evaluator.__file__ = str(
    evaluator_path
)

benchmark_evaluator.run_chat = validated_run_chat


# Load the original evaluator functions
compiled_source = compile(
    source_tree,
    str(evaluator_path),
    "exec"
)

exec(
    compiled_source,
    benchmark_evaluator.__dict__
)




temporary_status_codes = {
    500, 502, 503, 504
}

temporary_errors = {
    "API request timed out",
    "API connection error"
}

retry_state = {
    "failures": 0
}


# Reset retry state before each PR evaluation
def reset_evaluation_retry():

    retry_state["failures"] = 0


# Updated evaluator API function
def validated_run_chat(
    model,
    messages,
    temperature=0.0,
    max_tokens=None,
    response_format=None,
    max_retries=5
):

    prompt = convert_messages(messages)

    response_schema = convert_response_format(
        response_format
    )

    if max_tokens is None:

        max_tokens = 8192

    # Make only one request per evaluator attempt
    result = adapter.call_gemini_with_retry(
        prompt=prompt,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        response_schema=response_schema,
        max_attempts=1
    )

    adapter.log_api_result(
        result=result,
        stage="swrbench_evaluation"
    )

    status = result.get("status_code")

    error = result.get("error")

    # Stop when the available quota is exhausted
    if (
        status == 429
        or error == "Local daily request allowance reached"
    ):

        reset_evaluation_retry()

        raise RuntimeError(
            "API quota reached. Pause the experiment."
        )

    # Handle unsuccessful API responses
    if not result["success"]:

        temporary_failure = (
            status in temporary_status_codes
            or error in temporary_errors
        )

        if temporary_failure:

            retry_state["failures"] += 1

            failure_count = retry_state["failures"]

            if failure_count < 3:

                waiting_time = 5 * (
                    2 ** (failure_count - 1)
                )

                print(
                    "Temporary API failure:",
                    status or error
                )

                print(
                    "Waiting",
                    waiting_time,
                    "seconds before retry."
                )

                time.sleep(waiting_time)

            else:

                reset_evaluation_retry()

        else:

            reset_evaluation_retry()

            raise RuntimeError(
                "Non-retryable API failure: "
                + str(error)
            )

        return None

    response = result["response"]

    # Validate structured JSON responses
    if response_format is not None:

        try:

            parsed_response = json.loads(response)

        except json.JSONDecodeError:

            print("Validation failure: Invalid JSON")

            return None

        original_schema = response_format[
            "json_schema"
        ]["schema"]

        if not validate_response(
            parsed_response,
            original_schema
        ):

            print(
                "Validation failure: Schema mismatch"
            )

            return None

    reset_evaluation_retry()

    return response


# Connect the updated function
benchmark_evaluator.run_chat = validated_run_chat

reset_evaluation_retry()




temporary_errors.add("Incomplete or empty response")


strategies = ['diff_only','fixed_balanced','diff_first','adaptive_v2']
def load(path): return json.loads(path.read_text(encoding='utf-8'))
def lines(path): return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]
package_path = output_path / 'heldout_context_packages.json'
rows = load(package_path)
packages = {(r['instance_id'],r['strategy']):r['package'] for r in rows}
manifest = lines(output_path / 'evaluation_split_manifest.jsonl')
selected_ids = sorted(r['instance_id'] for r in manifest if r['split']=='test')
assert len(manifest)==len({r['instance_id'] for r in manifest})==1000
assert len(selected_ids)==200
assert len(rows)==len(packages)==800 and set(packages)=={(i,s) for i in selected_ids for s in strategies}
source_records = {r['instance_id']:r for r in lines(next(project_path.rglob('swr_datasets_d5c5.jsonl')))}
assert len(source_records)==1000
assert Counter(source_records[i]['change_introduced'] for i in selected_ids)=={True:100,False:100}
for (i,s),p in packages.items():
    assert p['instance_id']==i and p['strategy']==s and not p['failed_files']
    assert p['diff_used']==sum(len(h['content']) for h in p['diff_context'])
    assert p['repository_used']==sum(len(c['formatted_content']) for c in p['repository_context'])
    assert p['total_used']==p['diff_used']+p['repository_used']<=10000
    assert p['diff_used']<=p['initial_diff_budget'] and p['repository_used']<=p['repository_budget']
assert adapter.review_model=='gemini-3.5-flash-lite' and adapter.evaluation_model=='gemini-3.1-flash-lite'
protocol={'package_sha256':hashlib.sha256(package_path.read_bytes()).hexdigest(),'evaluator_sha256':original_hash,'review_model':adapter.review_model,'evaluation_model':adapter.evaluation_model,'temperature':0.0,'review_max_tokens':4096,'evaluation_max_tokens':32768}
result_path=output_path/'heldout_live_results.json'
state=load(result_path) if result_path.exists() else {'protocol':protocol,'results':[]}
assert state['protocol']==protocol
results=state['results']
index={(r['instance_id'],r['strategy']):r for r in results}
assert len(index)==len(results) and set(index)<=set(packages)
def save_progress():
    tmp=result_path.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(make_json_safe(state),f,ensure_ascii=False,allow_nan=False)
        f.flush(); os.fsync(f.fileno())
    tmp.replace(result_path)
def summary():
    print('Reviews:',sum(bool(r.get('review')) for r in results),'/800 | Evaluations:',sum(isinstance(r.get('evaluation'),dict) for r in results),'/800',flush=True)
print('PREFLIGHT PASSED: 200 PRs / 800 packages; no API calls yet',flush=True)
print('Run only one instance. Existing adapter quota limits:',adapter.model_limits,flush=True)
evaluation_args=SimpleNamespace(model=adapter.evaluation_model,temperature=0.0,max_tokens=32768)
logger=logging.getLogger('heldout_experiment')
try:
    for instance_id in selected_ids:
        for strategy in strategies:
            key=(instance_id,strategy)
            package=packages[key]
            record=index.get(key)
            if record is not None and isinstance(record.get('evaluation'),dict): continue
            if record is None:
                record={'instance_id':instance_id,'strategy':strategy,'evaluation':None}
                results.append(record); index[key]=record
            if not record.get('review'):
                diff_text='\n'.join(h['content'] for h in package['diff_context'])
                repo_text='\n'.join(c['formatted_content'] for c in package['repository_context'])
                prompt=('Review the following pull request. Identify concrete correctness issues, bugs and regressions. Explain each issue and its location. If no issues are found, state that clearly.\n\n'+f'CODE DIFF:\n{diff_text}\n\nREPOSITORY CONTEXT:\n{repo_text}')
                response=adapter.call_gemini_with_retry(prompt=prompt,model=adapter.review_model,temperature=0.0,max_tokens=4096,max_attempts=3)
                adapter.log_api_result(response,'heldout_review',instance_id,strategy)
                if not response['success']:
                    record['review_error']=response.get('error'); save_progress()
                    if response.get('status_code') in (400,401,403,404,429) or 'allowance' in str(response.get('error')): raise RuntimeError(str(response.get('error')))
                    continue
                record.update(review=response['response'],review_model=adapter.review_model,evaluation_model=adapter.evaluation_model,context_characters=package['total_used'],input_tokens=response.get('input_tokens'),output_tokens=response.get('output_tokens'),response_time=response.get('response_time'))
                record.pop('review_error',None); save_progress()
            item={'instance':copy.deepcopy(source_records[instance_id]),'pred':{'instance_id':instance_id,'review':record['review']}}
            reset_evaluation_retry()
            try:
                evaluation=benchmark_evaluator.evaluate_one(evaluation_args,item,logger)
            finally: reset_evaluation_retry()
            if isinstance(evaluation,dict) and str(evaluation.get('identified_as_good')).strip().lower() in ('yes','no') and isinstance(evaluation.get('pred_points'),list):
                record['evaluation']=evaluation; record.pop('evaluation_error',None)
            else: record['evaluation_error']='No valid evaluation'
            save_progress(); print(instance_id,strategy,flush=True); summary()
except KeyboardInterrupt:
    print('Interrupted; saved progress retained')
finally:
    save_progress(); summary()

"""Where usage data comes from. It never comes from the pull request itself.

METRICS_SOURCE=sample      made-up numbers in sample_metrics.json, for demos (always labelled SAMPLE)
METRICS_SOURCE=cloudwatch  the last 14 days of the running server with the same Name tag
anything else              no usage data
"""
import datetime, json, os
from pathlib import Path

SAMPLE_FILE = Path(__file__).resolve().parent / "sample_metrics.json"
DAYS = 14


def from_cloudwatch(name):
    import boto3  # only needed for real data
    region = os.environ.get("AWS_REGION") or "ap-south-1"
    ec2 = boto3.client("ec2", region_name=region)
    found = ec2.describe_instances(Filters=[{"Name": "tag:Name", "Values": [name]},
                                            {"Name": "instance-state-name", "Values": ["running"]}])
    servers = [i for r in found["Reservations"] for i in r["Instances"]]
    if len(servers) != 1:  # none, or we cannot tell which one is meant
        return None
    watch = boto3.client("cloudwatch", region_name=region)
    end = datetime.datetime.now(datetime.timezone.utc)

    def hourly(namespace, metric):
        return watch.get_metric_statistics(
            Namespace=namespace, MetricName=metric,
            Dimensions=[{"Name": "InstanceId", "Value": servers[0]["InstanceId"]}],
            StartTime=end - datetime.timedelta(days=DAYS), EndTime=end, Period=3600,
            Statistics=["Average", "Maximum"])["Datapoints"]

    cpu = hourly("AWS/EC2", "CPUUtilization")
    memory = hourly("CWAgent", "mem_used_percent")  # exists only with the CloudWatch agent
    if not cpu:
        return None
    return {"live_type": servers[0]["InstanceType"], "hours": min(len(cpu), len(memory) or len(cpu)),
            "cpu_avg": sum(p["Average"] for p in cpu) / len(cpu),
            "cpu_peak": max(p["Maximum"] for p in cpu),
            "mem_peak": max(p["Maximum"] for p in memory) if memory else None}


def usage(name):
    """Returns (data, where it came from) or (None, "")."""
    source = os.environ.get("METRICS_SOURCE", "")
    if not name:
        return None, ""
    try:
        if source == "sample":
            data = json.loads(SAMPLE_FILE.read_text()).get(name)
            return data, "SAMPLE usage data (demo, not real)" if data else ""
        if source == "cloudwatch":
            data = from_cloudwatch(name)
            return data, "CloudWatch usage, last 14 days" if data else ""
    except Exception as e:  # missing data must never become a made-up answer
        print(f"cost agent: could not read usage for {name}: {type(e).__name__}: {str(e)[:200]}", flush=True)
    return None, ""
